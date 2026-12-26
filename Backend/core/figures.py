"""Figures extracted from uploaded PDFs. Owner: agent C."""
import asyncio
import hashlib
import io
import os
import re
import threading
import time
import uuid
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Callable, List, NamedTuple, Optional, Tuple

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from scipy import ndimage
from sqlalchemy import delete, select

from db.database import DocChunk, Figure, UploadedDoc

STORAGE_DIR = Path(__file__).resolve().parents[1] / "storage" / "figures"

# PDFium is not thread-safe: every use of it in this process must hold this lock.
PDFIUM_LOCK = threading.Lock()

MAX_FIGURES = 60
MAX_PAGES = 400
MAX_SECONDS = 60
MAX_PAGE_OBJECTS = 12_000      # a page at this limit takes pdfplumber about ten seconds
NEARBY_CHARS = 1200
LABEL_CHARS = 400

BODY_WORDS = 8                 # a line this long is prose, not a label inside a figure
SEED_GAP = 40                  # points between a caption and its figure
GROW_GAP = 28                  # points between parts of one figure
RENDER_SCALE = 3               # 216 dpi
RENDER_MAX_PX = 1600

# Relevance limits, calibrated with the ms-marco cross-encoder on figures from real PDFs.
MAX_RELATED = 3
MIN_SCORE = 0.9                # answer vs. caption + nearby text
MIN_CAPTION_SCORE = 0.3        # answer vs. caption alone, when they share no word
MIN_SCORE_NO_CAPTION = 0.97
MIN_SHARED_NO_CAPTION = 1 / 3  # share of the answer's words also found near the figure
WINDOW_WORDS = 90

NUMBER = r"(\d+(?:[.\-]\d+)*|[A-Z]\.?\d+)"
CAPTION_RE = re.compile(rf"^((?i:fig(?:ure)?s?|table|tab))\b\.?\s*{NUMBER}\s*[a-z]?\s*(?:$|[.:|()\u2013\u2014-]|(?=[A-Z\"\u201c]))")
REFERENCE_RE = re.compile(rf"\bfig(?:ure)?s?\b\.?\s*{NUMBER}[a-z]?(?:\s*(?:,|and|&)\s*{NUMBER}\b)?", re.I)
STOP_WORDS = set("""a an and are as at be been between by can each for from has have how in into is it its of on or such
    that the their them then these they this through to used using via was were when where which while with within
    figure figures fig diagram illustration image shows showing shown illustrating example overview system systems
    model models data based approach method results""".split())


class Box(NamedTuple):
    x0: float
    top: float
    x1: float
    bottom: float

    @property
    def width(self):
        return self.x1 - self.x0

    @property
    def height(self):
        return self.bottom - self.top

    def union(self, other):
        return Box(min(self.x0, other.x0), min(self.top, other.top), max(self.x1, other.x1), max(self.bottom, other.bottom))

    def x_overlaps(self, other, slack=0):
        return self.x0 - slack < other.x1 and other.x0 - slack < self.x1

    def contains_centre(self, other, slack=0):
        return (self.x0 - slack <= (other.x0 + other.x1) / 2 <= self.x1 + slack
                and self.top - slack <= (other.top + other.bottom) / 2 <= self.bottom + slack)


class Line(NamedTuple):
    box: Box
    text: str
    first_font: tuple
    last_font: tuple

    @property
    def is_body(self):
        return len(self.text.split()) >= BODY_WORDS


class Shape(NamedTuple):
    box: Box
    key: object                # equal keys on several pages mean page furniture
    raster: bool


class PageData(NamedTuple):
    number: int
    box: Box
    crop: Box
    lines: List[Line]
    shapes: List[Shape]


class Caption(NamedTuple):
    kind: str
    number: str
    text: str
    box: Box


# ─── Reading pages ────────────────────────────────────────

def _too_complex(page) -> bool:
    count = 0
    for obj in page.get_objects(max_depth=6):
        count += 1
        if obj.type == pdfium_c.FPDF_PAGEOBJ_PATH:
            count += max(0, pdfium_c.FPDFPath_CountSegments(obj)) // 8
        if count > MAX_PAGE_OBJECTS:
            return True
    return False


def _lines(page) -> List[Line]:
    words = page.extract_words(return_chars=True)
    rows = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        for row in reversed(rows[-6:]):
            last = row[-1]
            overlap = min(last["bottom"], word["bottom"]) - max(last["top"], word["top"])
            if overlap > 0.5 * min(last["bottom"] - last["top"], word["bottom"] - word["top"]):
                row.append(word)
                break
        else:
            rows.append([word])

    lines = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        run = [row[0]]
        for word in row[1:] + [None]:
            if word and word["x0"] - run[-1]["x1"] < max(10, 1.2 * word["chars"][0]["size"]):
                run.append(word)
                continue
            box = Box(run[0]["x0"], min(w["top"] for w in run), run[-1]["x1"], max(w["bottom"] for w in run))
            fonts = [(w["chars"][0]["fontname"], round(w["chars"][0]["size"], 1)) for w in (run[0], run[-1])]
            lines.append(Line(box, re.sub(r"\(cid:\d+\)\s*", "", " ".join(w["text"] for w in run)), *fonts))
            run = [word]
    return sorted(lines, key=lambda l: (l.box.top, l.box.x0))


def _shapes(page, bounds: Box) -> List[Shape]:
    shapes = []
    for kind in ("image", "rect", "curve", "line"):
        for obj in page.objects.get(kind, []):
            box = Box(max(obj["x0"], bounds.x0), max(obj["top"], bounds.top),
                      min(obj["x1"], bounds.x1), min(obj["bottom"], bounds.bottom))
            if box.width < 0 or box.height < 0:
                continue
            if kind == "image":
                key = hashlib.md5(obj["stream"].rawdata or b"").hexdigest()
            else:
                key = (kind, *(round(v) for v in box))
            shapes.append(Shape(box, key, kind == "image"))
    return shapes


def _read_pages(pdf_bytes: bytes, skip: set, deadline: float) -> List[PageData]:
    pages = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for index in range(min(len(pdf.pages), MAX_PAGES)):
            if time.monotonic() > deadline:
                break
            if index in skip:
                continue
            page = pdf.pages[index]
            try:
                crop = Box(*page.cropbox)
                pages.append(PageData(index + 1, Box(*page.bbox), crop, _lines(page), _shapes(page, crop)))
            except Exception as exc:
                print(f"Figures: skipped page {index + 1}: {exc}")
            finally:
                page.close()
    return pages


def _drop_furniture(pages: List[PageData], page_count: int) -> Tuple[List[PageData], Counter]:
    """Remove what repeats on many pages (logos, header bars, running titles) and page backgrounds."""
    def line_key(line):
        return re.sub(r"\d+", "#", line.text), round(line.box.top)

    def shape_key(shape):
        return shape.key, *(round(v / 4) for v in shape.box)

    repeated = Counter(key for page in pages for key in {line_key(line) for line in page.lines})
    placed = Counter(key for page in pages for key in {shape_key(shape) for shape in page.shapes})
    seen = Counter(key for page in pages for key in {shape.key for shape in page.shapes})
    limit = 3 if page_count > 3 else 2
    kept = []
    for page in pages:
        page_area = page.crop.width * page.crop.height
        shapes = []
        for shape in page.shapes:
            area = shape.box.width * shape.box.height
            # In a short document, a large picture shown twice may still be a figure.
            times = placed[shape_key(shape)]
            if area < 0.85 * page_area and times < (limit if area < 0.1 * page_area else 3):
                shapes.append(shape)
        margin = 0.12 * page.crop.height
        lines = [l for l in page.lines if repeated[line_key(l)] < limit
                 or page.crop.top + margin < l.box.top < page.crop.bottom - margin]
        kept.append(page._replace(shapes=shapes, lines=lines))
    return kept, seen


# ─── Finding figures on a page ────────────────────────────

def _captions(lines: List[Line]) -> List[Caption]:
    captions = []
    for i, line in enumerate(lines):
        match = CAPTION_RE.match(line.text)
        if not match:
            continue
        box, texts, last = line.box, [line.text], line
        for nxt in lines[i + 1:]:
            if len(texts) == 6 or nxt.box.top - last.box.bottom > 0.8 * last.box.height:
                break
            if nxt.box.top < last.box.bottom - 2 or not nxt.box.x_overlaps(box):
                continue
            if nxt.first_font != last.last_font or CAPTION_RE.match(nxt.text):
                break
            box, last = box.union(nxt.box), nxt
            texts.append(nxt.text)
        kind = "figure" if match[1].lower().startswith("fig") else "table"
        captions.append(Caption(kind, match[2].rstrip("."), " ".join(texts)[:600], box))
    return captions


def _column(page: PageData, caption: Caption) -> Tuple[float, float]:
    """Horizontal range a captioned figure can occupy: its text column, or the page if centred."""
    centre = (caption.box.x0 + caption.box.x1) / 2
    if abs(centre - (page.crop.x0 + page.crop.x1) / 2) < 0.08 * page.crop.width:
        return page.crop.x0, page.crop.x1
    body = [l.box for l in page.lines if l.is_body and l.box.x_overlaps(caption.box)]
    if not body:
        return page.crop.x0, page.crop.x1
    return (min(caption.box.x0, median(b.x0 for b in body)) - 15,
            max(caption.box.x1, median(b.x1 for b in body)) + 15)


def _prose_between(lines: List[Line], a: Box, b: Box) -> bool:
    low, high = min(a.bottom, b.bottom), max(a.top, b.top)
    return any(l.is_body and low - 2 < (l.box.top + l.box.bottom) / 2 < high + 2
               and l.box.x_overlaps(a) and l.box.x_overlaps(b) for l in lines)


def _shapes_beside(page: PageData, caption: Caption, used: set, above: bool) -> List[int]:
    """Indexes of the shapes forming the block directly above (or below) a caption."""
    left, right = _column(page, caption)
    cap = caption.box
    middle = (cap.top + cap.bottom) / 2

    def on_side(box):
        if not left <= (box.x0 + box.x1) / 2 <= right:
            return False
        if above:
            return (box.top + box.bottom) / 2 < middle and box.bottom < cap.bottom + 6
        return (box.top + box.bottom) / 2 > middle and box.top > cap.top - 6

    free = [i for i, s in enumerate(page.shapes) if i not in used and on_side(s.box)]
    chosen, region = [], None
    for i in free:
        box = page.shapes[i].box
        gap = cap.top - box.bottom if above else box.top - cap.bottom
        if gap < SEED_GAP and box.x_overlaps(cap, 60) and not _prose_between(page.lines, box, cap):
            chosen.append(i)
            region = box if region is None else region.union(box)

    grew = bool(chosen)
    while grew:
        grew = False
        members = set(chosen)
        for i in free:
            box = page.shapes[i].box
            if i in members:
                continue
            gap = max(region.top - box.bottom, box.top - region.bottom)
            is_rule = box.height < 3 and box.width > 0.4 * page.crop.width
            if gap < (6 if is_rule else GROW_GAP) and box.x_overlaps(region, 60) \
                    and not _prose_between(page.lines, box, region):
                chosen.append(i)
                region = region.union(box)
                grew = True
    return chosen


def _region(page: PageData, indexes: List[int], caption: Optional[Caption]) -> Box:
    """Bounding box of the shapes plus the labels touching them, without the caption."""
    region = page.shapes[indexes[0]].box
    for i in indexes[1:]:
        region = region.union(page.shapes[i].box)
    if caption:
        above = region.top < caption.box.top
        for line in page.lines:
            box = line.box
            if line.is_body or CAPTION_RE.match(line.text) or region.contains_centre(box):
                continue
            in_caption = caption.box.contains_centre(box)
            if not in_caption and region.contains_centre(box, 10) and box.width < 0.5 * page.crop.width:
                region = region.union(box)
        if above:
            region = region._replace(bottom=min(region.bottom, caption.box.top - 1))
        else:
            region = region._replace(top=max(region.top, caption.box.bottom + 1))
        region = Box(region.x0 - 4, region.top - 4, region.x1 + 4, region.bottom + (0 if above else 4))
    crop = page.crop
    return Box(max(region.x0, crop.x0), max(region.top, crop.top), min(region.x1, crop.x1), min(region.bottom, crop.bottom))


def _is_drawing(page: PageData, indexes: List[int]) -> bool:
    """Whether vector shapes are a drawing, not a frame or rules around text."""
    shapes = [page.shapes[i] for i in indexes]
    if any(s.raster for s in shapes):
        return True
    region = _region(page, indexes, None)
    inner = {s.key for s in shapes
             if s.box.width * s.box.height < 0.8 * region.width * region.height
             and not (s.box.height < 3 and s.box.width > 0.8 * region.width)}
    return len(inner) >= 3


def _find_figures(page: PageData, seen: Counter, page_count: int) -> List[Tuple[Optional[Caption], Box]]:
    found, used = [], set()
    captions = _captions(page.lines)
    for caption in (c for c in captions if c.kind == "figure"):
        for above in (True, False):
            indexes = _shapes_beside(page, caption, used, above)
            if not indexes or not _is_drawing(page, indexes):
                continue
            region = _region(page, indexes, caption)
            if region.width < 50 or region.height < 35:
                continue
            used.update(indexes)
            found.append((caption, region))
            break
    for caption in (c for c in captions if c.kind == "table"):
        for above in (True, False):
            used.update(_shapes_beside(page, caption, used, above))

    if page.number == 1 and page_count > 1:
        return found           # uncaptioned pictures on a cover are logos and decoration
    for i, shape in enumerate(page.shapes):
        box = shape.box
        if i in used or not shape.raster or seen[shape.key] > 1:
            continue
        if any(box.contains_centre(region) or region.contains_centre(box) for _, region in found):
            continue
        words_on_top = sum(len(l.text.split()) for l in page.lines if box.contains_centre(l.box))
        big_enough = box.width >= 100 and box.height >= 75 \
            and box.width * box.height >= 0.03 * page.crop.width * page.crop.height
        if big_enough and max(box.width / box.height, box.height / box.width) < 5 and words_on_top < 40:
            found.append((None, _region(page, [i], None)))
    return found


def _nearby_text(page: PageData, region: Box, caption: Optional[Caption], mentions: dict) -> str:
    """Sentences that mention the figure, then its own labels, then the prose closest to it."""
    parts = list(mentions.get(caption.number, []))[:3] if caption else []
    labels = " ".join(l.text for l in page.lines if region.contains_centre(l.box) and re.search(r"[^\W\d]{3}", l.text))
    if labels:
        parts.append(labels[:LABEL_CHARS])

    def distance(line):
        return max(region.top - line.box.bottom, line.box.top - region.bottom, 0)

    close = [l for l in page.lines
             if not region.contains_centre(l.box)
             and not (caption and caption.box.contains_centre(l.box))
             and distance(l) < 200 and re.search(r"[^\W\d]{3}", l.text)]
    chosen, size = [], sum(map(len, parts))
    for line in sorted(close, key=distance):
        if size + len(line.text) > NEARBY_CHARS:
            break
        chosen.append(line)
        size += len(line.text) + 1
    chosen.sort(key=lambda l: (l.box.top, l.box.x0))
    return " ".join(parts + [l.text for l in chosen])


def _mentions(pages: List[PageData], regions: dict) -> dict:
    """Figure number -> sentences of the running text that refer to it."""
    text = " ".join(
        l.text for p in pages for l in p.lines
        if not CAPTION_RE.match(l.text) and not any(r.contains_centre(l.box) for _, r in regions.get(p.number, [])))
    found = {}
    for sentence in re.split(r"(?<=[.!?])(?<!\b[Ff]ig\.)(?<!\b[Ff]igs\.)\s+(?=[A-Z\d])", text):
        for match in REFERENCE_RE.finditer(sentence):
            start = max(0, match.start() - 200)
            snippet = sentence[start:start + 400].strip()
            for number in filter(None, match.groups()):
                sentences = found.setdefault(number, [])
                if snippet not in sentences:
                    sentences.append(snippet)
    return found


# ─── Rendering ────────────────────────────────────────────

def _is_blank_or_text(grey: np.ndarray, captioned: bool) -> bool:
    if grey.std() < 3:
        return True
    if captioned:
        return False
    background = np.bincount(grey.ravel(), minlength=256).argmax()
    ink = np.abs(grey.astype(int) - int(background)) > 60
    if ink.mean() > 0.35:
        return False
    labels, count = ndimage.label(ink)
    if not count:
        return True
    boxes = ndimage.find_objects(labels)
    height, width = grey.shape
    return all(b[0].stop - b[0].start < 0.12 * height and b[1].stop - b[1].start < 0.25 * width for b in boxes)


def _render(document, page: PageData, region: Box, captioned: bool):
    pdf_page = document[page.number - 1]
    try:
        scale = min(RENDER_SCALE, RENDER_MAX_PX / max(region.width, region.height))
        crop = (region.x0 - page.crop.x0, page.crop.bottom - region.bottom,
                page.crop.x1 - region.x1, region.top - page.crop.top)
        image = pdf_page.render(scale=scale, crop=tuple(max(0, v) for v in crop)).to_pil().convert("RGB")
    finally:
        pdf_page.close()
    if _is_blank_or_text(np.asarray(image.convert("L")), captioned):
        return None
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue(), image.width, image.height


def extract_figures(pdf_bytes: bytes) -> List[dict]:
    """-> [{page, caption, nearby_text, png: bytes, width, height}]

    Never raises: a damaged PDF gives the figures that could still be read.
    """
    deadline = time.monotonic() + MAX_SECONDS
    figures = []
    document = None
    try:
        with PDFIUM_LOCK:
            document = pdfium.PdfDocument(pdf_bytes)
            page_count = len(document)
            too_complex = set()
            for index in range(min(page_count, MAX_PAGES)):
                try:
                    page = document[index]
                    try:
                        if _too_complex(page):
                            too_complex.add(index)
                    finally:
                        page.close()
                except pdfium.PdfiumError:
                    too_complex.add(index)

        pages = _read_pages(pdf_bytes, too_complex, deadline)
        pages, seen = _drop_furniture(pages, page_count)
        regions = {}
        for page in pages:
            try:
                regions[page.number] = _find_figures(page, seen, page_count)
            except Exception as exc:
                print(f"Figures: skipped page {page.number}: {exc}")
        mentions = _mentions(pages, regions)
        for page in pages:
            try:
                for caption, region in regions.get(page.number, []):
                    if len(figures) >= MAX_FIGURES or time.monotonic() > deadline:
                        return figures
                    with PDFIUM_LOCK:
                        rendered = _render(document, page, region, bool(caption))
                    if rendered:
                        png, width, height = rendered
                        figures.append({
                            "page": page.number,
                            "caption": caption.text if caption else "",
                            "nearby_text": _nearby_text(page, region, caption, mentions),
                            "png": png, "width": width, "height": height,
                        })
            except Exception as exc:
                print(f"Figures: skipped page {page.number}: {exc}")
    except Exception as exc:
        print(f"Figures: could not read the PDF: {exc}")
    finally:
        if document is not None:
            with PDFIUM_LOCK:
                document.close()
    return figures


# ─── Storage ──────────────────────────────────────────────

def _directory() -> Path:
    return Path(os.getenv("FIGURES_DIR") or STORAGE_DIR)


def figure_path(figure: Figure) -> Path:
    return _directory() / Path(figure.image_path).name


def _write_images(figures: List[dict], names: List[str]) -> None:
    directory = _directory()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        for figure, name in zip(figures, names):
            (directory / name).write_bytes(figure["png"])
    except OSError:
        _remove_images([directory / name for name in names])
        raise


def _remove_images(paths: List[Path]) -> None:
    for path in paths:
        path.unlink(missing_ok=True)


async def save_figures(db, user_id: int, doc_id: int, figures: List[dict]) -> int:
    """Write PNGs and Figure rows (caller commits). Returns the count."""
    names = [f"{doc_id}_{uuid.uuid4().hex}.png" for _ in figures]
    await asyncio.to_thread(_write_images, figures, names)
    db.add_all([
        Figure(user_id=user_id, doc_id=doc_id, page=f["page"], caption=f["caption"], nearby_text=f["nearby_text"],
               image_path=name, width=f["width"], height=f["height"])
        for f, name in zip(figures, names)
    ])
    return len(figures)


async def delete_figures(db, doc_id: int) -> None:
    """Remove rows and image files of a document (caller commits)."""
    rows = (await db.execute(select(Figure).where(Figure.doc_id == doc_id))).scalars().all()
    await db.execute(delete(Figure).where(Figure.doc_id == doc_id))
    await asyncio.to_thread(_remove_images, [figure_path(row) for row in rows])


# ─── Choosing figures for an answer ───────────────────────

def _references(text: str) -> set:
    return {number for match in REFERENCE_RE.finditer(text) for number in match.groups() if number}


def _terms(text: str) -> set:
    words = re.findall(r"[^\W_]{3,}", text.lower())
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words if w not in STOP_WORDS}


def _windows(answer: str) -> List[str]:
    """Split a long answer into groups of sentences, so that one topic is compared at a time."""
    windows = [""]
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", answer):
        if windows[-1] and len((windows[-1] + sentence).split()) > WINDOW_WORDS:
            windows.append("")
        windows[-1] = f"{windows[-1]} {sentence}".strip()
    return windows


def _relevance(answer: str, figure: Figure, title: str, scorer: Callable) -> float:
    """Best score of the figure against any part of the answer, or 0 if it is not relevant."""
    nearby = figure.nearby_text or ""
    if not (title or nearby):
        return 0.0
    best = 0.0
    for window in _windows(answer):
        text = f"{title}. {nearby}" if title else nearby
        score = float(scorer(window, [text])[0])
        terms = _terms(window)
        if title:
            relevant = score >= MIN_SCORE and (
                terms & _terms(title) or float(scorer(window, [title])[0]) >= MIN_CAPTION_SCORE)
        else:
            shared = len(terms & _terms(nearby))
            relevant = score >= MIN_SCORE_NO_CAPTION and shared >= max(3, MIN_SHARED_NO_CAPTION * len(terms))
        if relevant:
            best = max(best, score)
    return best


async def related_figures(db, user_id: int, answer: str, cited: List[Tuple[int, int]], scorer: Callable) -> List[dict]:
    """Contract Figure dicts from cited (doc_id, page) pairs that are relevant to the answer; else []."""
    answer = re.sub(r"\s*\[\d+\]", "", answer or "").strip()
    pairs = {(int(doc_id), int(page)) for doc_id, page in cited}
    if not answer or not pairs:
        return []
    doc_ids = {doc_id for doc_id, _ in pairs}
    rows = (await db.execute(
        select(Figure, UploadedDoc.filename)
        .join(UploadedDoc, UploadedDoc.id == Figure.doc_id)
        .where(Figure.user_id == user_id, UploadedDoc.user_id == user_id, Figure.doc_id.in_(doc_ids))
        .order_by(Figure.doc_id, Figure.page, Figure.id)
    )).all()
    if not rows:
        return []

    chunks = (await db.execute(
        select(DocChunk.doc_id, DocChunk.page, DocChunk.text)
        .where(DocChunk.user_id == user_id, DocChunk.doc_id.in_(doc_ids))
    )).all()
    referred = {(doc_id, number) for doc_id in doc_ids for number in _references(answer)}
    referred |= {(doc_id, number) for doc_id, page, text in chunks if (doc_id, page) in pairs
                 for number in _references(text)}

    related = []
    for figure, filename in rows:
        caption = figure.caption or ""
        match = CAPTION_RE.match(caption)
        on_cited_page = (figure.doc_id, figure.page) in pairs
        if not on_cited_page and not (match and (figure.doc_id, match[2]) in referred):
            continue
        title = caption[match.end():].strip(" .:|\u2013\u2014-") if match else caption
        score = await asyncio.to_thread(_relevance, answer, figure, title, scorer)
        if score:
            related.append({
                "id": figure.id, "doc_id": figure.doc_id, "filename": filename, "page": figure.page,
                "caption": caption, "url": f"/figures/{figure.id}/image", "score": round(score, 4),
            })
    return sorted(related, key=lambda f: -f["score"])[:MAX_RELATED]
