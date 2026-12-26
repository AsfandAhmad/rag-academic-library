"""Figure extraction, storage, relevance and the image endpoint."""
import asyncio
import io
import os
import re
import tempfile
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/figures.db")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough-0123456789")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core import figures as figs
from core.figures import delete_figures, extract_figures, related_figures, save_figures
from db.database import Base, DocChunk, Figure, UploadedDoc, get_db
from routes.auth import get_current_user
from routes.figures import router

PROSE = ("Rainwater collects in the upper cistern and moves slowly through the sand bed before it reaches "
         "the storage tank, where volunteers measure turbidity every morning and write the result down. ") * 4


# ─── PDF building ─────────────────────────────────────────

def picture(seed=0, size=(640, 400)):
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    for i in range(4):
        height = 80 + (i * 97 + seed * 53) % 260
        draw.rectangle([40 + i * 150, size[1] - 20 - height, 150 + i * 150, size[1] - 20], fill=(40 + i * 50, 90, 160))
    return ImageReader(image)


def logo():
    image = Image.new("RGB", (400, 300), "navy")
    ImageDraw.Draw(image).ellipse([80, 40, 320, 260], fill="gold")
    return ImageReader(image)


def text_picture():
    image = Image.new("RGB", (700, 460), "white")
    draw = ImageDraw.Draw(image)
    for i in range(22):
        draw.text((20, 15 + i * 20), "This picture holds nothing except ordinary lines of typed text. " * 2, fill="black")
    return ImageReader(image)


def write(pdf, text, y, x=56, width=480, size=12):
    pdf.setFont("Helvetica", size)
    for line in simpleSplit(text, "Helvetica", size, width):
        pdf.drawString(x, y, line)
        y -= size * 1.3
    return y


def draw_chart(pdf, x, y, width=300, height=160):
    """An unframed vector chart with axis labels, its bottom left corner at (x, y)."""
    pdf.line(x, y, x + width, y)
    pdf.line(x, y, x, y + height)
    for i in range(5):
        pdf.rect(x + 15 + i * 55, y, 35, 30 + i * 25, fill=1)
        pdf.setFont("Helvetica", 9)
        pdf.drawString(x + 20 + i * 55, y - 12, f"Day {i}")


def make(*pages, pagesize=(595, 842), furniture=None):
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=pagesize)
    for page in pages:
        if furniture:
            furniture(pdf)
        page(pdf)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


def prose_page(pdf):
    write(pdf, PROSE, 700)


def raster_page(caption, seed=0):
    def page(pdf):
        y = write(pdf, PROSE, 700)
        pdf.drawImage(picture(seed), 120, y - 230, width=352, height=220)
        if caption:
            write(pdf, caption, y - 248, x=120, size=10)
        write(pdf, "The harvest festival is held in autumn and everyone in the valley brings bread. " * 2, y - 300)
    return page


def colours(figure):
    return Image.open(io.BytesIO(figure["png"])).convert("RGB")


# ─── Extraction ───────────────────────────────────────────

def test_raster_figure_logo_and_text_only_page():
    def furniture(pdf):
        pdf.drawImage(logo(), 440, 745, width=120, height=80)

    found = extract_figures(make(
        prose_page, raster_page("Figure 1: Water moving through the sand filter"), prose_page, prose_page,
        furniture=furniture))
    assert len(found) == 1
    figure = found[0]
    assert figure["page"] == 2
    assert figure["caption"] == "Figure 1: Water moving through the sand filter"
    assert "turbidity" in figure["nearby_text"] and "Water moving" not in figure["nearby_text"]
    image = colours(figure)
    assert image.size == (figure["width"], figure["height"]) and image.width > 1000
    assert image.width / image.height == pytest.approx(360 / 228, rel=0.05)
    assert any(count > 1000 and colour == (40, 90, 160) for count, colour in image.getcolors(1 << 24))


def test_text_only_document_has_no_figures():
    assert extract_figures(make(prose_page, prose_page)) == []


def test_unframed_vector_chart_is_found_with_its_labels():
    def page(pdf):
        write(pdf, "Results", 780, size=16)
        y = write(pdf, PROSE, 750)
        draw_chart(pdf, 140, y - 200)
        write(pdf, "Fig. 3. Turbidity by day of filtering", y - 235, x=170, size=10)
        write(pdf, "As Fig. 3 makes clear, turbidity falls. " + PROSE, y - 270)

    found = extract_figures(make(page))
    assert [f["caption"] for f in found] == ["Fig. 3. Turbidity by day of filtering"]
    assert found[0]["nearby_text"].startswith("As Fig. 3 makes clear")
    assert "Day 0 Day 1" in found[0]["nearby_text"]
    # Axis labels are inside the crop; the prose above and the caption below are not.
    assert found[0]["height"] / found[0]["width"] == pytest.approx(180 / 308, rel=0.12)


def test_vector_shapes_without_caption_are_ignored():
    assert extract_figures(make(lambda pdf: draw_chart(pdf, 140, 400), prose_page)) == []


def test_tables_are_not_figures():
    def ruled(pdf):
        for i in range(6):
            pdf.line(100, 500 + i * 20, 400, 500 + i * 20)
            pdf.line(100 + i * 60, 500, 100 + i * 60, 600)
        write(pdf, "Table 1: Daily readings", 485, x=170, size=10)

    def scanned(pdf):
        pdf.drawImage(picture(), 120, 400, width=352, height=220)
        write(pdf, "Table 2: Weekly readings", 385, x=200, size=10)

    assert extract_figures(make(prose_page, ruled, scanned)) == []


def test_frame_around_text_is_not_a_figure():
    def page(pdf):
        pdf.rect(50, 500, 490, 150)
        write(pdf, PROSE, 630, x=60, width=460)
        write(pdf, "Figure 1: Notes from the volunteers", 485, x=180, size=10)

    assert extract_figures(make(page)) == []


def test_sentence_that_starts_with_figure_is_not_a_caption():
    captions = [figs.CAPTION_RE.match(t) for t in (
        "Figure 1 shows how water moves through the bed", "Figure 2 and 3 are similar", "figures are drawn", "Table salt")]
    assert captions == [None] * 4
    for text, number in (("Figure 1: Flow", "1"), ("FIG. 2. Flow", "2"), ("Figure 3.1 \u2014 Flow", "3.1"),
                         ("Fig 4 Flow of water", "4"), ("Figure 5", "5"), ("Figure 6a) Flow", "6"), ("Figure A.1: Flow", "A.1")):
        match = figs.CAPTION_RE.match(text)
        assert match and match[2] == number, text


def test_uncaptioned_photo_is_kept_but_icons_rules_scans_and_cover_art_are_not():
    def cover(pdf):
        pdf.drawImage(picture(5), 150, 500, width=300, height=180)

    def photo(pdf):
        prose_page(pdf)
        pdf.drawImage(picture(1), 120, 200, width=352, height=220)

    def clutter(pdf):
        prose_page(pdf)
        pdf.drawImage(picture(2), 100, 300, width=40, height=30)
        pdf.drawImage(picture(3), 50, 250, width=490, height=20)

    def scan(pdf):
        pdf.drawImage(picture(4), 0, 0, width=595, height=842)

    def typed(pdf):
        pdf.drawImage(text_picture(), 100, 300, width=390, height=256)

    found = extract_figures(make(cover, photo, clutter, scan, typed))
    assert [(f["page"], f["caption"]) for f in found] == [(2, "")]


def test_captions_above_and_two_figures_on_a_page():
    def page(pdf):
        for top, number in ((780, 1), (440, 2)):
            write(pdf, f"Figure {number}: Picture number {number}", top, x=200, size=10)
            pdf.drawImage(picture(number), 120, top - 230, width=352, height=220)

    found = extract_figures(make(page))
    assert [f["caption"][:8] for f in found] == ["Figure 1", "Figure 2"]
    assert found[0]["png"] != found[1]["png"]


def test_two_columns_do_not_mix():
    def page(pdf):
        for x, number in ((50, 1), (315, 2)):
            y = write(pdf, PROSE, 780, x=x, width=230, size=10)
            draw_chart(pdf, x, 300, width=215, height=120) if number == 2 else \
                pdf.drawImage(picture(1), x, 290, width=225, height=140)
            write(pdf, f"Figure {number}: Side {number} of the river", 265, x=x + 20, size=9)
            write(pdf, PROSE, 235, x=x, width=230, size=10)

    found = extract_figures(make(page))
    assert [f["caption"][:8] for f in found] == ["Figure 1", "Figure 2"]
    assert found[0]["width"] == pytest.approx(3 * 233, abs=15)


def test_image_strips_become_one_figure():
    strips = Image.new("RGB", (640, 400), "white")
    ImageDraw.Draw(strips).polygon([(20, 380), (320, 20), (620, 380)], fill="teal")

    def page(pdf):
        for i in range(4):
            part = strips.crop((0, i * 100, 640, i * 100 + 100))
            pdf.drawImage(ImageReader(part), 120, 600 - i * 55, width=352, height=55)
        write(pdf, "Figure 1: The hill above the village", 415, x=150, size=10)

    found = extract_figures(make(page))
    assert len(found) == 1 and found[0]["height"] > 600


@pytest.mark.parametrize("rotation", [0, 90])
def test_crop_box_and_rotation(rotation):
    import PyPDF2
    from PyPDF2.generic import RectangleObject
    reader = PyPDF2.PdfReader(io.BytesIO(make(raster_page("Figure 1: Water moving through the filter"))))
    page = reader.pages[0]
    page.cropbox = RectangleObject((40, 60, 560, 800))
    if rotation:
        page.rotate(rotation)
    writer = PyPDF2.PdfWriter()
    writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    found = extract_figures(out.getvalue())
    if rotation:
        assert len(found) <= 1       # sideways captions may be unreadable, but it must not crash
        return
    image = colours(found[0])
    # The chart's bars sit on the crop's edge margins exactly as in the uncropped page.
    assert image.getpixel((image.width // 2, 40)) == (255, 255, 255)
    assert image.width / image.height == pytest.approx(360 / 228, rel=0.05)
    assert (40, 90, 160) in {colour for _, colour in image.getcolors(1 << 24)}


def test_damaged_and_hostile_input_never_raises(monkeypatch):
    good = make(raster_page("Figure 1: Flow"), raster_page("Figure 2: Flow", 2))
    assert extract_figures(b"") == [] and extract_figures(b"%PDF-1.4 nonsense") == []
    for size in range(0, len(good), max(1, len(good) // 12)):
        extract_figures(good[:size])

    real = figs._find_figures

    def broken(page, *args):
        if page.number == 1:
            raise ValueError("bad page")
        return real(page, *args)
    monkeypatch.setattr(figs, "_find_figures", broken)
    assert [f["page"] for f in extract_figures(good)] == [2]


def test_limits(monkeypatch):
    pdf = make(*[raster_page(f"Figure {i}: Flow", i) for i in range(1, 5)])
    monkeypatch.setattr(figs, "MAX_FIGURES", 2)
    assert len(extract_figures(pdf)) == 2
    monkeypatch.setattr(figs, "MAX_PAGE_OBJECTS", 3)
    assert extract_figures(pdf) == []
    monkeypatch.undo()
    monkeypatch.setattr(figs, "MAX_SECONDS", -1)
    assert extract_figures(pdf) == []


# ─── Storage, relevance, endpoint ─────────────────────────

ALICE, BOB = 1, 2
PNG = b"\x89PNG\r\n\x1a\n fake but stored byte for byte"


def overlap_scorer(query, texts):
    """Share of the query's words found in the text."""
    def words(text):
        return set(re.findall(r"[a-z]{4,}", text.lower())) - {"figures"}
    return [len(words(query) & words(t)) / max(1, len(words(query))) for t in texts]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """run(coroutine_function) calls it with a session on a fresh database."""
    monkeypatch.setenv("FIGURES_DIR", str(tmp_path / "figures"))
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    loop = asyncio.new_event_loop()

    async def call(function):
        async with session() as db:
            result = await function(db)
            await db.commit()
            return result

    async def create():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    loop.run_until_complete(create())
    runner = lambda function: loop.run_until_complete(call(function))
    runner.session = session
    yield runner
    loop.run_until_complete(engine.dispose())
    loop.close()


def item(page, caption, nearby, png=PNG):
    return {"page": page, "caption": caption, "nearby_text": nearby, "png": png, "width": 10, "height": 8}


WATER = "Water passes through the sand filter into the storage tank"
BREAD = "Bakers knead dough before sunrise"


@pytest.fixture
def library(run):
    async def fill(db):
        db.add_all([
            UploadedDoc(id=1, user_id=ALICE, filename="water.pdf"),
            UploadedDoc(id=2, user_id=ALICE, filename="bread.pdf"),
            UploadedDoc(id=3, user_id=BOB, filename="secret.pdf"),
            DocChunk(id="a", user_id=ALICE, doc_id=1, page=1, chunk_index=0, text=f"{WATER}, as Figure 1 shows."),
            DocChunk(id="b", user_id=ALICE, doc_id=1, page=3, chunk_index=0, text=f"{WATER} again."),
        ])
        await save_figures(db, ALICE, 1, [
            item(2, "Figure 1: Sand filter and storage tank", WATER),
            item(4, "Figure 2: Sand filter seen from above", WATER)])
        await save_figures(db, ALICE, 2, [item(1, "Figure 1: Kneading dough", BREAD)])
        await save_figures(db, BOB, 3, [item(2, "Figure 1: Sand filter and storage tank", WATER)])
    run(fill)
    return run


def related(run, answer, cited, user=ALICE, scorer=overlap_scorer):
    return run(lambda db: related_figures(db, user, answer, cited, scorer))


def test_save_and_delete_figures(library, tmp_path):
    folder = tmp_path / "figures"
    assert len(list(folder.iterdir())) == 4
    assert all(p.read_bytes() == PNG for p in folder.iterdir())
    library(lambda db: delete_figures(db, 1))
    left = library(lambda db: db.execute(select(Figure.doc_id))).scalars().all()
    assert sorted(left) == [2, 3] and len(list(folder.iterdir())) == 2
    assert library(lambda db: save_figures(db, ALICE, 1, [])) == 0


def test_relevant_figure_on_cited_page(library):
    found = related(library, f"{WATER} [1].", [(1, 2)])
    assert found == [{"id": 1, "doc_id": 1, "filename": "water.pdf", "page": 2,
                      "caption": "Figure 1: Sand filter and storage tank", "url": "/figures/1/image", "score": 1.0}]


def test_irrelevant_or_uncited_figures_are_left_out(library):
    assert related(library, f"{BREAD} [1].", [(1, 2)]) == []
    assert related(library, f"{WATER} [1].", [(2, 1)]) == []
    assert related(library, f"{WATER} [1].", [(1, 3)]) == []
    assert related(library, f"{WATER} [1].", []) == []
    assert related(library, "", [(1, 2)]) == []


def test_figure_named_by_the_cited_text_or_the_answer(library):
    assert [f["page"] for f in related(library, WATER, [(1, 1)])] == [2]
    assert [f["page"] for f in related(library, f"{WATER} (Fig. 2)", [(1, 3)])] == [4]
    assert [f["page"] for f in related(library, f"{WATER} (figures 1 and 2)", [(1, 3)])] == [2, 4]
    assert related(library, f"{BREAD} (Fig. 2)", [(1, 3)]) == []


def test_other_users_figures_never_appear(library):
    assert related(library, WATER, [(3, 2)]) == []
    assert related(library, WATER, [(1, 2)], user=BOB) == []


def test_prose_match_without_caption_match_is_not_enough(run):
    async def fill(db):
        db.add(UploadedDoc(id=1, user_id=ALICE, filename="a.pdf"))
        await save_figures(db, ALICE, 1, [item(1, "Figure 1: Map of the valley", WATER)])
    run(fill)
    assert related(run, WATER, [(1, 1)]) == []


def test_uncaptioned_figure_needs_stronger_evidence(run):
    async def fill(db):
        db.add(UploadedDoc(id=1, user_id=ALICE, filename="a.pdf"))
        await save_figures(db, ALICE, 1, [item(1, "", WATER), item(1, "Figure 1: Sand filter", WATER)])
    run(fill)
    fixed = lambda value: lambda query, texts: [value] * len(texts)
    assert len(related(run, WATER, [(1, 1)], scorer=fixed(0.99))) == 2
    assert [f["caption"] for f in related(run, WATER, [(1, 1)], scorer=fixed(0.93))] == ["Figure 1: Sand filter"]
    assert related(run, WATER, [(1, 1)], scorer=fixed(0.5)) == []
    assert [f["caption"] for f in related(run, "The filter works", [(1, 1)], scorer=fixed(0.99))] == ["Figure 1: Sand filter"]


def test_at_most_three_best_first(run):
    async def fill(db):
        db.add(UploadedDoc(id=1, user_id=ALICE, filename="a.pdf"))
        await save_figures(db, ALICE, 1, [item(1, f"Figure {i}: Sand filter {i}", f"score {i}") for i in range(1, 6)])
    run(fill)

    def scorer(query, texts):
        return [0.9 + int(m[1]) / 100 if (m := re.search(r"score (\d)", t)) else 0 for t in texts]
    found = related(run, WATER, [(1, 1)], scorer=scorer)
    assert [f["score"] for f in found] == [0.95, 0.94, 0.93]


@pytest.fixture
def client(library):
    app = FastAPI()
    app.include_router(router, prefix="/figures")

    async def session():
        async with library.session() as db:
            yield db
    app.dependency_overrides[get_db] = session
    return TestClient(app)


def sign_in(client, user_id):
    client.app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)


def test_image_endpoint(client, tmp_path):
    assert client.get("/figures/1/image").status_code == 401
    sign_in(client, ALICE)
    response = client.get("/figures/1/image")
    assert response.status_code == 200 and response.content == PNG
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"].startswith("private")

    missing = client.get("/figures/999/image")
    foreign = client.get("/figures/4/image")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json() == {"detail": "Figure not found"}
    sign_in(client, BOB)
    assert client.get("/figures/1/image").status_code == 404
    assert client.get("/figures/4/image").status_code == 200

    for path in (tmp_path / "figures").iterdir():
        path.unlink()
    assert client.get("/figures/4/image").status_code == 404


def test_image_endpoint_cannot_leave_the_figures_folder(client, library, tmp_path):
    (tmp_path / "outside.png").write_bytes(b"secret")

    async def tamper(db):
        (await db.get(Figure, 1)).image_path = "../outside.png"
    library(tamper)
    sign_in(client, ALICE)
    assert client.get("/figures/1/image").status_code == 404
