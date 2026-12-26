"""Website settings and accounts. /site is public; everything under /admin needs an administrator."""
import os

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.generator import get_generator
from core.guardrails import server_limit
from core.inputs import RowId, Text
from core.site import PUBLIC, Site, load_site, save_site
from db.database import Feedback, QueryLog, UploadedDoc, User, UserRole, get_db
from routes.auth import require_role

public = APIRouter()
router = APIRouter(dependencies=[Depends(require_role(UserRole.admin))])

USERS_SHOWN = 50
LABELS = {"max_upload_mb": "largest book size", "questions_per_minute": "questions per minute",
          "uploads_per_hour": "books per hour"}


@public.get("/site")
async def get_site(db: AsyncSession = Depends(get_db)):
    return (await load_site(db)).model_dump(include=PUBLIC)


@router.get("/settings")
async def get_settings(db: AsyncSession = Depends(get_db)):
    return (await load_site(db)).model_dump()


@router.put("/settings")
async def put_settings(changes: dict, db: AsyncSession = Depends(get_db)):
    """Fields left out keep their saved value."""
    try:
        site = Site(**{**(await load_site(db)).model_dump(), **changes})
    except ValidationError as exc:
        raise HTTPException(422, _problem(exc.errors()[0])) from None
    return (await save_site(db, site)).model_dump()


def _problem(error: dict) -> str:
    field, limits = str(error["loc"][0]), error.get("ctx") or {}
    name = LABELS.get(field, field.replace("_", " "))
    if error["type"] == "extra_forbidden":
        return "This setting does not exist."
    if error["type"] == "value_error":
        return str(limits["error"])
    if "max_length" in limits:
        return f"The {name} is too long. The limit is {limits['max_length']} characters."
    if "ge" in limits or "le" in limits:
        return f"The {name} must be a whole number from 1 to {20 if field == 'max_upload_mb' else 1000}."
    return f"Please check the {name}. The value is not valid."


@router.get("/overview")
async def overview(db: AsyncSession = Depends(get_db)):
    async def count(model, *where):
        return await db.scalar(select(func.count()).select_from(model).where(*where))
    return {
        "users": await count(User),
        "books": await count(UploadedDoc),
        "questions": await count(QueryLog),
        "helpful": await count(Feedback, Feedback.rating == 1),
        "not_helpful": await count(Feedback, Feedback.rating == 0),
        # Keys themselves are only ever in Backend/.env
        "answers_by": "groq" if get_generator().mode == "llm" else "quotes",
        "vectors_in": os.getenv("VECTOR_BACKEND") or ("pinecone" if os.getenv("PINECONE_API_KEY") else "local"),
        "server_limits": {"questions_per_minute": server_limit("ask"), "uploads_per_hour": server_limit("upload")},
    }


@router.get("/users")
async def users(search: Text = Query("", max_length=200), db: AsyncSession = Depends(get_db)):
    where = []
    if search.strip():
        where = [or_(User.name.icontains(search.strip(), autoescape=True),
                     User.email.icontains(search.strip(), autoescape=True))]
    books = select(func.count()).where(UploadedDoc.user_id == User.id).correlate(User).scalar_subquery()
    questions = select(func.count()).where(QueryLog.user_id == User.id).correlate(User).scalar_subquery()
    rows = (await db.execute(
        select(User, books, questions).where(*where).order_by(User.created_at.desc(), User.id.desc()).limit(USERS_SHOWN)
    )).all()
    return {
        "total": await db.scalar(select(func.count()).select_from(User).where(*where)),
        "users": [{"id": u.id, "name": u.name, "email": u.email, "role": u.role.value, "books": b, "questions": q}
                  for u, b, q in rows],
    }


class RoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: UserRole


@router.put("/users/{user_id}/role")
async def set_role(user_id: RowId, data: RoleUpdate, db: AsyncSession = Depends(get_db)):
    # One statement, so two administrators cannot remove each other at the same moment and leave none.
    other = aliased(User)
    another_admin = select(other.id).where(other.role == UserRole.admin, other.id != user_id).exists()
    change = update(User).where(User.id == user_id).values(role=data.role).execution_options(synchronize_session=False)
    if data.role != UserRole.admin:
        change = change.where(or_(User.role != UserRole.admin, another_admin))
    changed = (await db.execute(change)).rowcount
    await db.commit()
    if not changed:
        if await db.scalar(select(User.id).where(User.id == user_id)) is None:
            raise HTTPException(404, "This account does not exist.")
        raise HTTPException(400, "This is the only administrator. Make someone else an administrator first.")
    return {"id": user_id, "role": data.role.value}
