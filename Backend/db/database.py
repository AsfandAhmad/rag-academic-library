from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy import Column, Integer, String, DateTime, Float, Text, Enum, UniqueConstraint, text
from datetime import datetime
import enum
import os
from pathlib import Path

# Ensure db directory exists
DB_DIR = Path(__file__).parent
DB_DIR.mkdir(exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite+aiosqlite:///{DB_DIR}/rag_library.db")

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()

# ─── Enums ────────────────────────────────────────────────
class UserRole(str, enum.Enum):
    student = "student"
    faculty = "faculty"
    admin   = "admin"

# ─── Models ───────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id            = Column(Integer, primary_key=True, index=True)
    email         = Column(String, unique=True, index=True, nullable=False)
    name          = Column(String, nullable=False)
    hashed_password = Column(String, nullable=True)   # null for Google OAuth users
    role          = Column(Enum(UserRole), default=UserRole.student)
    google_id     = Column(String, nullable=True)
    created_at    = Column(DateTime, default=datetime.utcnow)


class QueryLog(Base):
    __tablename__ = "query_logs"

    id            = Column(Integer, primary_key=True, index=True)
    user_id       = Column(Integer, nullable=False)
    question      = Column(Text, nullable=False)
    answer        = Column(Text, nullable=False)
    sources       = Column(Text, nullable=True)       # JSON string of sources
    response_time = Column(Float, nullable=True)      # seconds
    payload       = Column(Text, nullable=True)       # JSON of the full /query/ask response
    created_at    = Column(DateTime, default=datetime.utcnow)


class DocChunk(Base):
    __tablename__ = "doc_chunks"

    id          = Column(String, primary_key=True)     # same id as the vector
    user_id     = Column(Integer, nullable=False, index=True)
    doc_id      = Column(Integer, nullable=False, index=True)
    page        = Column(Integer, nullable=False)
    chunk_index = Column(Integer, nullable=False)
    text        = Column(Text, nullable=False)


class Figure(Base):
    __tablename__ = "figures"

    id          = Column(Integer, primary_key=True, index=True)
    user_id     = Column(Integer, nullable=False, index=True)
    doc_id      = Column(Integer, nullable=False, index=True)
    page        = Column(Integer, nullable=False)
    caption     = Column(Text, nullable=True)
    nearby_text = Column(Text, nullable=True)
    image_path  = Column(String, nullable=False)
    width       = Column(Integer, nullable=True)
    height      = Column(Integer, nullable=True)


class ResearchSettings(Base):
    __tablename__ = "research_settings"

    user_id = Column(Integer, primary_key=True)
    data    = Column(Text, nullable=False)             # JSON, see docs/CONTRACTS.md


class SiteSettings(Base):
    __tablename__ = "site_settings"

    id   = Column(Integer, primary_key=True)           # always 1
    data = Column(Text, nullable=False)                # JSON, see core/site.py


class Feedback(Base):
    __tablename__ = "feedbacks"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, nullable=False)
    query_id   = Column(Integer, nullable=False)
    rating     = Column(Integer, nullable=False)      # 1 = thumbs up, 0 = thumbs down
    comment    = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class UploadedDoc(Base):
    __tablename__ = "uploaded_docs"
    # Never reuse a deleted document's id: saved research settings refer to ids.
    __table_args__ = {"sqlite_autoincrement": True}

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(Integer, nullable=False)
    filename     = Column(String, nullable=False)
    pinecone_ids = Column(Text, nullable=True)        # JSON list of vector IDs
    chunk_count  = Column(Integer, default=0)
    uploaded_at  = Column(DateTime, default=datetime.utcnow)
    category     = Column(String, nullable=True)
    description  = Column(Text, nullable=True)
    preview_text = Column(Text, nullable=True)
    stored_path  = Column(String, nullable=True)
    downloads    = Column(Integer, default=0)
    read_count   = Column(Integer, default=0)
    page_count   = Column(Integer, default=0)
    problem      = Column(Text, nullable=True)        # why an older document could not be read


class FavoriteDoc(Base):
    __tablename__ = "favorite_docs"

    id        = Column(Integer, primary_key=True, index=True)
    user_id   = Column(Integer, nullable=False)
    doc_id    = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("user_id", "doc_id", name="uq_favorite_user_doc"),
    )


# ─── Helpers ──────────────────────────────────────────────
async def init_db():
    """Create all tables on startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await _ensure_columns(conn)


async def _ensure_columns(conn):
    """Add columns missing from older SQLite databases (there are no migrations)."""
    wanted = {
        "uploaded_docs": {
            "category": "VARCHAR", "description": "TEXT", "preview_text": "TEXT", "stored_path": "VARCHAR",
            "downloads": "INTEGER DEFAULT 0", "read_count": "INTEGER DEFAULT 0", "page_count": "INTEGER DEFAULT 0",
            "problem": "TEXT",
        },
        "query_logs": {"payload": "TEXT"},
    }
    for table, columns in wanted.items():
        result = await conn.execute(text(f"PRAGMA table_info({table})"))
        existing = {row[1] for row in result.fetchall()}
        for name, kind in columns.items():
            if name not in existing:
                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {kind}"))


async def get_db():
    """Dependency: yields a DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()