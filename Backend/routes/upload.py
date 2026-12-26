from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Form
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, select, update
from collections import Counter
import asyncio
import json
import math
import os
import re
import uuid
from pathlib import Path
from weakref import WeakValueDictionary

from db.database import get_db, DocChunk, FavoriteDoc, UploadedDoc
from core.figures import delete_figures, extract_figures, save_figures
from core.guardrails import rate_limit, validate_upload
from core.inputs import RowId, Text, drop_broken_characters
from core.pdf_reader import PdfError, draw_page, read_pages
from core.site import load_site
from core.retriever import RetrieverError, get_retriever
from core.text import split_sentences
from routes.auth import get_current_user, User

router = APIRouter()

# Sizes in estimated model tokens. Both models stop reading at 512, including the question.
CHUNK_SIZE    = 220
CHUNK_OVERLAP = 45
NO_TEXT = "No text was found in this PDF. Scanned pages without a text layer cannot be read."
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
UPLOAD_INDEX_TIMEOUT_SECONDS = int(os.getenv("UPLOAD_INDEX_TIMEOUT_SECONDS", "600"))

STORAGE_DIR = Path(os.getenv("STORAGE_DIR") or Path(__file__).resolve().parents[1] / "storage")
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

_BULLET = re.compile(r"^(?:[•●▪■◦‣✓✔➢►–—*\uf000-\uf0ff-]\s*|\(?\d{1,2}[.)]\s|\(?[a-zA-Z][.)]\s)")


async def run_blocking_upload_step(label: str, func, *args):
    """Run slow upload work outside FastAPI's event loop with a clear timeout."""
    try:
        return await asyncio.wait_for(
            asyncio.to_thread(func, *args),
            timeout=UPLOAD_INDEX_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail=f"This took too long while {label}. Please try again.") from exc
    except PdfError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RetrieverError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        print(f"Failed while {label}: {type(exc).__name__}: {exc}")
        raise HTTPException(status_code=500, detail=f"Something went wrong while {label}. Please try again.") from exc


def join_lines(lines: list[str]) -> list[str]:
    """Rejoin wrapped lines of a page into sentences, bullets and headings."""
    lengths = sorted(len(l) for l in lines)
    full = lengths[int(len(lengths) * 0.9)] if lengths else 0
    blocks: list[str] = []
    previous = ""
    for line in lines:
        ended_short = len(previous) < 0.6 * full and not previous.endswith(",")
        if not blocks or _BULLET.match(line) or (ended_short and not line[0].islower()):
            blocks.append(line)
        elif blocks[-1].endswith("\u00ad"):
            blocks[-1] = blocks[-1][:-1] + line
        else:
            blocks[-1] += ("" if blocks[-1].endswith("-") else " ") + line
        previous = line
    return [s for block in blocks for s in split_sentences(block)]


def _drop_running_headers(pages: list[list[str]]) -> list[list[str]]:
    """Remove lines repeated at the top or bottom of most pages (titles, page numbers)."""
    def key(line):
        return re.sub(r"\d+", "#", line.lower())

    counts = Counter(k for lines in pages for k in {key(l) for l in lines[:4] + lines[-4:]})
    repeated = {k for k, n in counts.items() if len(pages) >= 4 and n > len(pages) / 2}
    return [
        [l for i, l in enumerate(lines) if not (key(l) in repeated and (i < 4 or i >= len(lines) - 4))]
        for lines in pages
    ]


def extract_text_from_pdf(file_bytes: bytes) -> tuple[list[dict], int]:
    """-> ([{page, units}] for pages with text, total page count). Raises PdfError for unusable files."""
    raw = read_pages(file_bytes)
    lines = [
        [" ".join(l.split()) for l in re.sub("[\ufffe\uffff\x00\x02]", "-", text).splitlines() if l.strip()]
        for text in raw
    ]
    pages = [{"page": i, "units": join_lines(l)} for i, l in enumerate(_drop_running_headers(lines), 1) if l]
    return pages, len(raw)


def count_tokens(text: str) -> int:
    """Cheap upper estimate of how many tokens the models will see."""
    return sum(math.ceil(len(w) / 6) for w in re.findall(r"\w+|[^\w\s]", text))


def chunk_units(units: list[str], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Pack whole sentences into chunks, one per line, repeating the last sentences of each chunk in the next."""
    pieces = []
    for unit in units:
        piece = []
        for word in unit.split():
            if piece and count_tokens(" ".join(piece + [word])) > size:
                pieces.append(" ".join(piece))
                piece = []
            piece.append(word)
        pieces.append(" ".join(piece))

    chunks, current, fresh = [], [], False
    for piece in pieces:
        if current and count_tokens(" ".join(current + [piece])) > size:
            if fresh:
                chunks.append("\n".join(current))
            tail = []
            for previous in reversed(current):
                if count_tokens(" ".join([previous] + tail)) > overlap:
                    break
                tail.insert(0, previous)
            if count_tokens(" ".join(tail + [piece])) > size:
                tail = []
            current, fresh = tail, False
        current.append(piece)
        fresh = True
    if current and fresh:
        chunks.append("\n".join(current))
    return chunks


def build_chunks(pages: list[dict], user_id: int, doc_id: int) -> list[dict]:
    """Chunks never cross a page, so every citation has exactly one page."""
    return [
        {
            "id": f"{doc_id}-{page['page']}-{index}-{uuid.uuid4().hex[:8]}",
            "text": text,
            "metadata": {"user_id": int(user_id), "doc_id": int(doc_id), "page": page["page"], "chunk": index},
        }
        for page in pages
        for index, text in enumerate(chunk_units(page["units"]))
    ]


def _write_file(path: Path, file_bytes: bytes):
    path.write_bytes(file_bytes)


async def _own_doc(db: AsyncSession, user: User, doc_id: int) -> UploadedDoc:
    """The user's document, or 404 (also for documents of other users)."""
    result = await db.execute(select(UploadedDoc).where(UploadedDoc.id == doc_id, UploadedDoc.user_id == user.id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _stored_file(doc: UploadedDoc) -> Path:
    path = Path(doc.stored_path) if doc.stored_path else None
    if not path or not path.is_file():
        raise HTTPException(status_code=404, detail="The file of this document is no longer available")
    return path


async def _delete_vectors(ids: list[str]) -> None:
    if ids:
        await run_blocking_upload_step("deleting the document", lambda: get_retriever().delete_by_ids(ids))


async def _index(db: AsyncSession, doc: UploadedDoc, pages: list[dict], page_count: int) -> int:
    """Store the vectors and DocChunk rows of a document and commit. Returns the chunk count.

    409 if the document was deleted, or indexed by someone else, in the meantime. A failure leaves no vectors.
    """
    chunks = build_chunks(pages, doc.user_id, doc.id)
    ids, before = [c["id"] for c in chunks], doc.pinecone_ids
    try:
        await run_blocking_upload_step("indexing the text", lambda: get_retriever().upsert_chunks(chunks))
        claimed = await db.execute(
            update(UploadedDoc)
            .where(UploadedDoc.id == doc.id, UploadedDoc.pinecone_ids.is_not_distinct_from(before))
            .values(pinecone_ids=json.dumps(ids), chunk_count=len(chunks), page_count=page_count)
            .execution_options(synchronize_session=False)
        )
        if not claimed.rowcount:
            await db.commit()       # nothing was written; a rollback would expire the objects of this request
            raise HTTPException(status_code=409, detail="This document was deleted while it was being added.")
        db.add_all([
            DocChunk(id=c["id"], user_id=doc.user_id, doc_id=doc.id, page=c["metadata"]["page"],
                     chunk_index=c["metadata"]["chunk"], text=c["text"])
            for c in chunks
        ])
        await db.commit()
    except Exception:
        await db.rollback()
        try:
            await _delete_vectors(ids)
        except HTTPException as exc:
            print(f"Vectors of document {doc.id} could not be removed: {exc.detail}")
        raise
    return len(chunks)


_older_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()


async def index_older_documents(db: AsyncSession, docs: list[UploadedDoc]) -> dict[int, str]:
    """Re-index documents uploaded before DocChunk existed; without this they could not be searched.

    Returns {doc id: explanation} for those that cannot be read. They are remembered and not tried again.
    """
    older = [d for d in docs if d.pinecone_ids]
    if not older:
        return {}
    result = await db.execute(select(DocChunk.doc_id).where(DocChunk.doc_id.in_([d.id for d in older])).distinct())
    indexed = set(result.scalars().all())
    unreadable = {}
    for doc in older:
        if doc.id in indexed:
            continue
        problem = doc.problem
        if not problem:
            lock = _older_locks.setdefault(doc.id, asyncio.Lock())
            async with lock:        # simultaneous questions wait for the first one
                problem = await _index_older(db, doc)
        if problem:
            unreadable[doc.id] = f"“{doc.filename}” cannot be searched. {problem}"
    return unreadable


async def _index_older(db: AsyncSession, doc: UploadedDoc) -> str | None:
    """Returns what is wrong with the document, if anything."""
    now = (await db.execute(
        select(UploadedDoc).where(UploadedDoc.id == doc.id).execution_options(populate_existing=True)
    )).scalar_one_or_none()
    done = await db.scalar(select(DocChunk.id).where(DocChunk.doc_id == doc.id).limit(1))
    if now is None or done or now.problem:
        return now and now.problem
    old_ids = json.loads(doc.pinecone_ids)
    try:
        data = await asyncio.to_thread(Path(doc.stored_path or "").read_bytes)
        pages, page_count = await run_blocking_upload_step("reading an older PDF", extract_text_from_pdf, data)
        problem = None if pages else NO_TEXT
    except OSError:
        problem = "Its file is no longer available. Please delete it and upload it again."
    except HTTPException as exc:
        print(f"Older document {doc.id} skipped: {exc.detail}")
        if exc.status_code != 400:
            return exc.detail      # not the PDF's fault, so the next question tries again
        problem = exc.detail
    if problem:
        await db.execute(update(UploadedDoc).where(UploadedDoc.id == doc.id).values(problem=problem))
        await db.commit()
        return problem
    try:
        await _index(db, doc, pages, page_count)
    except HTTPException as exc:
        if exc.status_code == 409:
            return None      # deleted in the meantime
        raise
    await _delete_vectors(old_ids)
    return None


async def _remove(db: AsyncSession, doc: UploadedDoc) -> None:
    """Delete a document and everything derived from it."""
    ids = json.loads(doc.pinecone_ids or "[]")
    await _delete_vectors(ids)
    # The row goes first: from here on nobody can finish indexing it.
    latest = await db.scalar(delete(UploadedDoc).where(UploadedDoc.id == doc.id).returning(UploadedDoc.pinecone_ids))
    await delete_figures(db, doc.id)
    await db.execute(delete(DocChunk).where(DocChunk.doc_id == doc.id))
    await db.execute(delete(FavoriteDoc).where(FavoriteDoc.doc_id == doc.id))
    await db.commit()
    await _delete_vectors([i for i in json.loads(latest or "[]") if i not in ids])      # indexed a moment ago
    if doc.stored_path:
        try:
            Path(doc.stored_path).unlink(missing_ok=True)
        except OSError as exc:
            print(f"Could not delete {doc.stored_path}: {exc}")


@router.post("/pdf", dependencies=[Depends(rate_limit("upload"))])
async def upload_pdf(
    file:         UploadFile = File(...),
    category:     Text | None = Form(None),
    description:  Text | None = Form(None),
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    site = await load_site(db)
    if not site.uploads_enabled:
        raise HTTPException(status_code=403, detail="Adding books is turned off at the moment. Please try again later.")
    # One byte over the limit is enough to know that the file is too large.
    max_bytes = min(site.max_upload_mb * 1024 * 1024, MAX_UPLOAD_BYTES)
    file_bytes = await file.read(max_bytes + 1)
    if len(file_bytes) > max_bytes:
        raise HTTPException(
            status_code=413, detail=f"This file is too large (the limit is {max_bytes // 1024 // 1024} MB).")
    # The limited reader goes first: validate_upload parses real PDFs inside the server process.
    reading = "reading the PDF"
    name = drop_broken_characters(file.filename or "")
    if b"%PDF-" in file_bytes[:1024]:
        pages, page_count = await run_blocking_upload_step(reading, extract_text_from_pdf, file_bytes)
        filename = await run_blocking_upload_step(reading, validate_upload, name, file_bytes)
    else:
        await run_blocking_upload_step(reading, validate_upload, name, file_bytes)
        raise HTTPException(status_code=400, detail="This file is not a PDF.")
    if not pages:
        raise HTTPException(status_code=400, detail=NO_TEXT)

    # The user's filename is only for display and never becomes part of a path.
    stored_path = STORAGE_DIR / f"{uuid.uuid4().hex}.pdf"
    doc = UploadedDoc(
        user_id=current_user.id, filename=filename, category=category, description=description,
        preview_text=" ".join(u for p in pages for u in p["units"])[:1200],
        stored_path=str(stored_path), page_count=page_count,
    )
    db.add(doc)
    # Committed before the slow steps so that indexing does not hold SQLite's write lock.
    await db.commit()
    db.expunge(doc)     # stays readable after a rollback

    try:
        await run_blocking_upload_step("saving the file", _write_file, stored_path, file_bytes)
        chunk_count = await _index(db, doc, pages, page_count)
    except Exception:
        await _remove(db, doc)
        raise

    figure_count = 0
    try:
        figures = await run_blocking_upload_step("reading the figures", extract_figures, file_bytes)
        figure_count = await save_figures(db, current_user.id, doc.id, figures)
        await db.flush()
        if await db.scalar(select(UploadedDoc.id).where(UploadedDoc.id == doc.id)) is None:
            await delete_figures(db, doc.id)
        await db.commit()
    except Exception as exc:
        # The text is already searchable; missing figures must not lose the document.
        print(f"Figures of document {doc.id} skipped: {type(exc).__name__}: {exc}")
        await db.rollback()
        figure_count = 0

    return {
        "message":     "PDF uploaded and indexed successfully",
        "filename":    filename,
        "pages":       page_count,
        "chunks":      chunk_count,
        "figures":     figure_count,
        "document_id": doc.id
    }


@router.get("/docs")
async def get_docs(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(UploadedDoc).where(UploadedDoc.user_id == current_user.id)
    )
    docs = result.scalars().all()
    return [
        {"id": d.id, "filename": d.filename, "uploaded_at": d.uploaded_at.isoformat()}
        for d in docs
    ]


@router.get("/docs/all")
async def get_all_docs(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    result = await db.execute(select(UploadedDoc).where(UploadedDoc.user_id == current_user.id))
    return [
        {
            "id":         d.id,
            "filename":   d.filename,
            "uploaded_at": d.uploaded_at.isoformat(),
            "uploaded_by": current_user.name,
            "category":    d.category,
            "description": d.description,
            "chunk_count": d.chunk_count,
            "page_count":  d.page_count,
            "downloads":   d.downloads,
            "read_count":  d.read_count,
            "can_delete":  True
        }
        for d in result.scalars().all()
    ]


@router.get("/my-docs")
async def get_my_docs(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(UploadedDoc).where(UploadedDoc.user_id == current_user.id)
    )
    docs = result.scalars().all()

    fav_result = await db.execute(
        select(FavoriteDoc.doc_id).where(FavoriteDoc.user_id == current_user.id)
    )
    fav_ids = {row[0] for row in fav_result.fetchall()}

    return [
        {
            "id":          d.id,
            "filename":    d.filename,
            "chunk_count": d.chunk_count,
            "page_count":  d.page_count,
            "uploaded_at": d.uploaded_at.isoformat(),
            "category":    d.category,
            "description": d.description,
            "preview":     d.preview_text,
            "downloads":   d.downloads,
            "read_count":  d.read_count,
            "is_favorite": d.id in fav_ids
        }
        for d in docs
    ]


@router.get("/stats")
async def get_stats(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(UploadedDoc).where(UploadedDoc.user_id == current_user.id)
    )
    docs = result.scalars().all()
    total_chunks = sum(d.chunk_count or 0 for d in docs)
    last_indexed = max((d.uploaded_at for d in docs), default=None)
    return {
        "total_docs":   len(docs),
        "total_chunks": total_chunks,
        "last_indexed": last_indexed.isoformat() if last_indexed else None
    }


@router.get("/{doc_id}/preview")
async def get_doc_preview(
    doc_id:       RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    doc = await _own_doc(db, current_user, doc_id)
    doc.read_count = (doc.read_count or 0) + 1
    await db.commit()

    return {"preview": doc.preview_text or ""}


@router.get("/{doc_id}/pages/{number}")
async def get_page_image(
    doc_id:       RowId,
    number:       RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    doc = await _own_doc(db, current_user, doc_id)
    path = _stored_file(doc)
    # Documents from before page counts were stored have 0; their PDF decides.
    if number < 1 or (doc.page_count and number > doc.page_count):
        raise HTTPException(status_code=404, detail="Page not found")
    png = await run_blocking_upload_step("drawing the page", lambda: draw_page(path.read_bytes(), number))
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{doc_id}/download")
@router.get("/docs/{doc_id}/download")
async def download_doc(
    doc_id:       RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    doc = await _own_doc(db, current_user, doc_id)
    path = _stored_file(doc)
    doc.downloads = (doc.downloads or 0) + 1
    await db.commit()

    return FileResponse(path=path, filename=doc.filename, media_type="application/pdf")


@router.post("/{doc_id}/favorite")
async def toggle_favorite(
    doc_id:       RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    await _own_doc(db, current_user, doc_id)
    existing = await db.execute(
        select(FavoriteDoc).where(
            FavoriteDoc.user_id == current_user.id,
            FavoriteDoc.doc_id == doc_id
        )
    )
    fav = existing.scalar_one_or_none()
    if fav:
        await db.execute(delete(FavoriteDoc).where(FavoriteDoc.id == fav.id))
        await db.commit()
        return {"is_favorite": False}

    new_fav = FavoriteDoc(user_id=current_user.id, doc_id=doc_id)
    db.add(new_fav)
    await db.commit()
    return {"is_favorite": True}


@router.delete("/{doc_id}")
@router.delete("/docs/{doc_id}")
async def delete_doc(
    doc_id:       RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    doc = await _own_doc(db, current_user, doc_id)
    filename = doc.filename
    await _remove(db, doc)

    return {"message": f"Document '{filename}' deleted successfully"}
