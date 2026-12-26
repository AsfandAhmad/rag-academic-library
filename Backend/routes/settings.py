import json
from dataclasses import asdict
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictInt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.context import MAX_TOKENS, THRESHOLDS, load_context, subject_key
from core.guardrails import check_question
from core.inputs import Text
from db.database import ResearchSettings, UploadedDoc, User, get_db
from routes.auth import get_current_user

router = APIRouter()

MAX_TOPIC = 200
MAX_CONDITIONS = 1000


class ResearchUpdate(BaseModel):
    """Fields left out keep their saved value."""
    doc_ids: List[StrictInt] = []
    subjects: List[Text] = []
    topic: Text = ""
    conditions: Text = ""
    strictness: Text = "balanced"
    answer_length: Text = "medium"


async def own_docs(db: AsyncSession, user_id: int) -> list:
    result = await db.execute(
        select(UploadedDoc).where(UploadedDoc.user_id == user_id).order_by(UploadedDoc.uploaded_at.desc())
    )
    return result.scalars().all()


def subject_names(docs: list) -> dict:
    """Lookup key -> display name, one entry per subject whatever its capitals or spacing."""
    names = {}
    for doc in docs:
        if subject_key(doc.category):
            names.setdefault(subject_key(doc.category), " ".join(doc.category.split()))
    return names


def _clean_choice(value: str, allowed: dict, label: str) -> str:
    if value not in allowed:
        raise HTTPException(400, f"{label} must be one of: {', '.join(allowed)}.")
    return value


def _clean_text(value: str, limit: int, label: str) -> str:
    value = value.replace("\x00", "").strip()
    if len(value) > limit:
        raise HTTPException(400, f"{label} can be at most {limit} characters long.")
    if value and check_question(value):
        raise HTTPException(
            400, f"{label} cannot change how Ustad Kamil works. Please describe only what you want to read about."
        )
    return value


@router.get("/research")
async def get_research(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return asdict(await load_context(db, user.id))


@router.put("/research")
async def put_research(
    data: ResearchUpdate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    new = data.model_dump(exclude_unset=True)
    docs = await own_docs(db, user.id)

    if "doc_ids" in new:
        new["doc_ids"] = list(dict.fromkeys(new["doc_ids"]))
        if not set(new["doc_ids"]) <= {d.id for d in docs}:
            raise HTTPException(404, "One of the chosen documents is not in your library.")
    if "subjects" in new:
        names = subject_names(docs)
        keys = list(dict.fromkeys(subject_key(s) for s in new["subjects"]))
        if not set(keys) <= set(names):
            raise HTTPException(400, "One of the chosen subjects does not match any of your documents.")
        new["subjects"] = [names[k] for k in keys]
    if "topic" in new:
        new["topic"] = " ".join(_clean_text(new["topic"], MAX_TOPIC, "The research topic").split())
    if "conditions" in new:
        new["conditions"] = _clean_text(new["conditions"], MAX_CONDITIONS, "The extra conditions")
    if "strictness" in new:
        _clean_choice(new["strictness"], THRESHOLDS, "Strictness")
    if "answer_length" in new:
        _clean_choice(new["answer_length"], MAX_TOKENS, "Answer length")

    saved = {**asdict(await load_context(db, user.id)), **new}
    await db.merge(ResearchSettings(user_id=user.id, data=json.dumps(saved)))
    await db.commit()
    return saved


@router.get("/research/options")
async def research_options(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    docs = await own_docs(db, user.id)
    return {
        "documents": [{"id": d.id, "filename": d.filename, "category": d.category} for d in docs],
        "subjects": sorted(subject_names(docs).values(), key=str.casefold),
    }
