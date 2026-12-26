from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, desc, select
from pydantic import BaseModel
from typing import List, Optional

import asyncio, json, re, time

from db.database import get_db, QueryLog, UploadedDoc
from core.citations import NOT_FOUND, remove_orders, verify_citations
from core.site import load_site
from core.context import load_context, out_of_scope_reason, prompt_conditions, resolve_doc_ids
from core.figures import related_figures
from core.generator import GenerationError, get_generator
from core.guardrails import check_question, rate_limit, sanitize_passage
from core.inputs import RowId, Text
from core.reranker import get_matcher, get_reranker
from core.retriever import RetrieverError, get_retriever
from core.text import is_reference_list
from routes.auth import get_current_user, User
from routes.upload import index_older_documents

router = APIRouter()

MAX_QUESTION_LENGTH = 2000
MAX_CANDIDATES = 12      # the evidence model needs about 0.3 seconds for each
MAX_PASSAGES = 5
EXCERPT_LENGTH = 300
EMPTY_LIBRARY = "Your library is empty. Please upload a PDF first, then ask your question again."


class QueryRequest(BaseModel):
    question: Text
    doc_ids:  Optional[List[int]] = None  # optional: search only these documents


class QueryResponse(BaseModel):
    query_id:       int
    question:       str
    answer:         str
    refused:        bool
    refusal_reason: Optional[str]
    mode:           str
    sources:        list
    figures:        list
    response_time:  float


def _shortlist(question: str, found: List[dict]) -> List[dict]:
    """The candidates worth the slow model: the best of the search and the best of the fast model, in turns."""
    if len(found) <= MAX_CANDIDATES:
        return found
    scores = get_matcher().score(question, [c["text"] for c in found])
    by_match = sorted(range(len(found)), key=lambda i: scores[i], reverse=True)
    turns = [i for pair in zip(range(len(found)), by_match) for i in pair]
    return [found[i] for i in list(dict.fromkeys(turns))[:MAX_CANDIDATES]]


def _retrieve(question: str, user_id: int, doc_ids: List[int], threshold: float) -> List[dict]:
    """Passages relevant enough to count as evidence, best first. Judged on the cleaned text, which is all we use."""
    found  = get_retriever().search(question, user_id=user_id, doc_ids=doc_ids)
    # Titles in a bibliography match many questions word for word and answer none, so they come last.
    found  = sorted(remove_orders(found, sanitize_passage), key=lambda c: is_reference_list(c["text"]))
    ranked = get_reranker().rerank(question, _shortlist(question, found), top_k=MAX_PASSAGES)
    return [c for c in ranked if c["rerank_score"] >= threshold]


def _source(index: int, chunk: dict) -> dict:
    text = " ".join(chunk["text"].split())
    return {
        "index":    index,
        "doc_id":   chunk["doc_id"],
        "filename": chunk["filename"],
        "page":     chunk["page"],
        "excerpt":  text if len(text) <= EXCERPT_LENGTH else text[:EXCERPT_LENGTH].rsplit(" ", 1)[0] + "…",
        "score":    round(chunk["rerank_score"], 4),
    }


async def _answer(db: AsyncSession, user: User, question: str, requested: Optional[List[int]]) -> dict:
    """Run the pipeline. -> answer, refusal_reason, sources, figures."""
    def refuse(reason: str, answer: str = NOT_FOUND) -> dict:
        return {"answer": answer, "refusal_reason": reason, "sources": [], "figures": []}

    blocked = check_question(question)
    if blocked:
        return refuse("injection", blocked)

    ctx  = await load_context(db, user.id)
    docs = (await db.execute(select(UploadedDoc).where(UploadedDoc.user_id == user.id))).scalars().all()
    if requested and not set(requested) <= {d.id for d in docs}:
        raise HTTPException(status_code=404, detail="Document not found")
    if not docs:
        return refuse("empty_library", EMPTY_LIBRARY)
    doc_ids = resolve_doc_ids(ctx, docs, requested)

    # Loading a model and scoring are slow, so they stay off the event loop.
    scorer = (await asyncio.to_thread(get_reranker)).score
    matcher = (await asyncio.to_thread(get_matcher)).score
    if not doc_ids:
        return refuse("not_found")

    unreadable = await index_older_documents(db, [d for d in docs if d.id in doc_ids])
    if len(unreadable) == len(doc_ids):
        return refuse("not_found", " ".join(unreadable.values()))
    passages = await asyncio.to_thread(_retrieve, question, user.id, doc_ids, ctx.threshold)
    outside = await asyncio.to_thread(out_of_scope_reason, question, ctx, matcher, passages)
    if outside:
        return refuse("out_of_scope", outside)
    if not passages:
        return refuse("not_found")

    draft = await asyncio.to_thread(
        get_generator().generate, question, passages, scorer, prompt_conditions(ctx), ctx.max_tokens)
    answer, cited = await asyncio.to_thread(verify_citations, draft, passages)
    if not cited:
        return refuse("not_found")

    pages = list(dict.fromkeys((c["doc_id"], c["page"]) for c in cited))
    try:
        figures = await related_figures(db, user.id, answer, pages, matcher)
    except Exception as exc:
        print(f"Related figures skipped: {type(exc).__name__}: {exc}")
        figures = []
    return {
        "answer":         answer,
        "refusal_reason": None,
        "sources":        [_source(i, c) for i, c in enumerate(cited, 1)],
        "figures":        figures,
    }


@router.post("/ask", response_model=QueryResponse, dependencies=[Depends(rate_limit("ask"))])
async def ask_question(
    request:      QueryRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    if len(question) > MAX_QUESTION_LENGTH:
        raise HTTPException(
            status_code=400, detail=f"This question is too long (the limit is {MAX_QUESTION_LENGTH} characters).")

    if not (await load_site(db)).asking_enabled:
        raise HTTPException(status_code=403, detail="Asking questions is turned off at the moment. Please try again later.")

    start_time = time.time()
    try:
        result = await _answer(db, current_user, question, request.doc_ids)
    except GenerationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RetrieverError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    response = {
        "question":      question,
        **result,
        "refused":       result["refusal_reason"] is not None,
        "mode":          get_generator().mode,
        "response_time": round(time.time() - start_time, 3),
    }
    log = QueryLog(
        user_id=current_user.id,
        question=question,
        answer=result["answer"],
        sources=json.dumps(result["sources"]),
        payload=json.dumps(response),
        response_time=response["response_time"]
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    return QueryResponse(query_id=log.id, **response)


def _saved_response(log: QueryLog) -> dict:
    """The full /ask response of a saved chat."""
    if log.payload:
        saved = json.loads(log.payload)
    else:
        # Chats from before payloads were stored: no document ids, and their scores were not real relevance.
        saved = {
            "question":       log.question,
            "answer":         re.sub(r"\[Source (\d+)\]", r"[\1]", log.answer),
            "refused":        False,
            "refusal_reason": None,
            "mode":           "llm",
            "sources": [
                {"index": s.get("index", i), "doc_id": None, "filename": s.get("filename", ""),
                 "page": int(s.get("page") or 0), "excerpt": s.get("excerpt", ""), "score": None}
                for i, s in enumerate(json.loads(log.sources or "[]"), 1)
            ],
            "figures":        [],
            "response_time":  log.response_time or 0.0,
        }
    return {"query_id": log.id, **saved, "created_at": log.created_at.isoformat()}


async def _own_log(db: AsyncSession, user: User, query_id: int) -> QueryLog:
    result = await db.execute(
        select(QueryLog).where(
            QueryLog.id == query_id,
            QueryLog.user_id == user.id
        )
    )
    log = result.scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=404, detail="Chat history item not found")
    return log


@router.get("/history")
async def get_query_history(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(QueryLog)
        .where(QueryLog.user_id == current_user.id)
        .order_by(desc(QueryLog.created_at), desc(QueryLog.id))
        .limit(100)
    )
    saved = [_saved_response(l) for l in result.scalars().all()]
    return [
        {"id": s["query_id"], **{k: s[k] for k in ("question", "answer", "refused", "response_time", "created_at")}}
        for s in saved
    ]


@router.get("/history/{query_id}")
async def get_query_history_item(
    query_id:     RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    return _saved_response(await _own_log(db, current_user, query_id))


@router.delete("/history/{query_id}")
async def delete_query_history_item(
    query_id:      RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    await db.delete(await _own_log(db, current_user, query_id))
    await db.commit()
    return {"message": "Chat history item deleted successfully"}


@router.delete("/history")
async def clear_query_history(
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    await db.execute(delete(QueryLog).where(QueryLog.user_id == current_user.id))
    await db.commit()
    return {"message": "Chat history cleared successfully"}
