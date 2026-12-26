"""A library made by the version before this rebuild (commit cc1a768) must keep working after the upgrade."""
import json
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import PASSWORD, clear_rate_limits

# Exactly what cc1a768's init_db() created.
OLD_SCHEMA = """
CREATE TABLE users (
 id INTEGER NOT NULL,
 email VARCHAR NOT NULL,
 name VARCHAR NOT NULL,
 hashed_password VARCHAR,
 role VARCHAR(7),
 google_id VARCHAR,
 created_at DATETIME,
 PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_email ON users (email);
CREATE INDEX ix_users_id ON users (id);
CREATE TABLE query_logs (
 id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 question TEXT NOT NULL,
 answer TEXT NOT NULL,
 sources TEXT,
 response_time FLOAT,
 created_at DATETIME,
 PRIMARY KEY (id)
);
CREATE INDEX ix_query_logs_id ON query_logs (id);
CREATE TABLE feedbacks (
 id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 query_id INTEGER NOT NULL,
 rating INTEGER NOT NULL,
 comment TEXT,
 created_at DATETIME,
 PRIMARY KEY (id)
);
CREATE INDEX ix_feedbacks_id ON feedbacks (id);
CREATE TABLE uploaded_docs (
 id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 filename VARCHAR NOT NULL,
 pinecone_ids TEXT,
 chunk_count INTEGER,
 uploaded_at DATETIME,
 category VARCHAR,
 description TEXT,
 preview_text TEXT,
 stored_path VARCHAR,
 downloads INTEGER,
 read_count INTEGER,
 PRIMARY KEY (id)
);
CREATE INDEX ix_uploaded_docs_id ON uploaded_docs (id);
CREATE TABLE favorite_docs (
 id INTEGER NOT NULL,
 user_id INTEGER NOT NULL,
 doc_id INTEGER NOT NULL,
 created_at DATETIME,
 PRIMARY KEY (id),
 CONSTRAINT uq_favorite_user_doc UNIQUE (user_id, doc_id)
);
CREATE INDEX ix_favorite_docs_id ON favorite_docs (id);
"""
PASSAGE = "Honeybees perform the waggle dance to tell nestmates the direction of nectar."
QUESTION = "How do honeybees perform the waggle dance?"


class OldLibrary:
    def __init__(self, client, path, headers):
        self.client, self.path, self.headers = client, path, headers

    def ask(self):
        return self.client.post("/query/ask", json={"question": QUESTION}, headers=self.headers)

    def rows(self, sql):
        with sqlite3.connect(self.path) as conn:
            return conn.execute(sql).fetchall()


@pytest.fixture
def old_library(fake_models, temp_storage, tmp_path, make_pdf, reset_rate_limits, monkeypatch):
    """-> open(extra books) starting today's app on yesterday's database. Books: [(filename, bytes or None)]."""
    from fastapi.testclient import TestClient
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker

    import db.database
    from conftest import reset_singletons
    from main import app
    from routes.auth import hash_password

    clients = []

    def open_library(books):
        path = tmp_path / "old.db"
        with sqlite3.connect(path) as conn:
            conn.executescript(OLD_SCHEMA)
            conn.execute("INSERT INTO users (id, email, name, hashed_password, role, created_at) "
                         "VALUES (1, 'old@example.com', 'Old Reader', ?, 'student', '2026-01-01 00:00:00.000000')",
                         (hash_password(PASSWORD),))
            for number, (filename, data) in enumerate(books, 1):
                stored = temp_storage / f"{tmp_path.name}-{number}_{filename}"
                if data is not None:
                    stored.write_bytes(data)
                conn.execute(
                    "INSERT INTO uploaded_docs (user_id, filename, pinecone_ids, chunk_count, uploaded_at, preview_text, "
                    "stored_path, downloads, read_count) VALUES (1, ?, ?, 1, '2026-01-01 00:00:00.000000', '', ?, 0, 0)",
                    (filename, json.dumps([f"{filename}_1_0_abcd1234"]), str(stored)))

        engine = create_async_engine(f"sqlite+aiosqlite:///{path}")
        current = db.database.engine
        for module in list(sys.modules.values()):
            if getattr(module, "engine", None) is current:
                monkeypatch.setattr(module, "engine", engine)
        monkeypatch.setattr(db.database, "AsyncSessionLocal",
                            sessionmaker(engine, class_=AsyncSession, expire_on_commit=False))
        reset_singletons()
        clear_rate_limits()
        client = TestClient(app, raise_server_exceptions=False)
        client.__enter__()
        clients.append((client, engine))
        login = client.post("/auth/login", data={"username": "old@example.com", "password": PASSWORD})
        assert login.status_code == 200, login.text
        return OldLibrary(client, path, {"Authorization": f"Bearer {login.json()['access_token']}"})

    yield open_library
    for client, engine in clients:
        client.portal.call(engine.dispose)
        client.__exit__(None, None, None)
    reset_singletons()


@pytest.mark.parametrize("bad", [b"%PDF-1.4\nthis file was cut off", b"", None], ids=["damaged", "empty", "missing"])
def test_one_unreadable_old_book_does_not_stop_the_others(old_library, make_pdf, bad):
    library = old_library([("bad.pdf", bad), ("bees.pdf", make_pdf([PASSAGE]))])
    for _ in range(2):
        response = library.ask()
        assert response.status_code == 200, response.text
        body = response.json()
        assert not body["refused"] and [s["filename"] for s in body["sources"]] == ["bees.pdf"]
    assert len(library.client.get("/upload/my-docs", headers=library.headers).json()) == 2


def test_only_unreadable_old_books_give_a_plain_refusal(old_library):
    response = old_library([("bad.pdf", b"%PDF-1.4\nthis file was cut off")]).ask()
    assert response.status_code == 200, response.text
    assert response.json()["refused"]


def test_first_questions_at_the_same_moment_index_an_old_book_once(old_library, make_pdf, monkeypatch):
    from core.embedder import Embedder

    library = old_library([("bees.pdf", make_pdf([PASSAGE, "Drones leave the hive in autumn."]))])
    real = Embedder.embed_batch

    def slow(self, texts):
        time.sleep(0.4)
        return real(self, texts)

    monkeypatch.setattr(Embedder, "embed_batch", slow)
    with ThreadPoolExecutor(4) as pool:
        responses = [f.result() for f in [pool.submit(library.ask) for _ in range(4)]]
    assert [r.status_code for r in responses] == [200] * 4, [r.text[:200] for r in responses]
    assert not any(r.json()["refused"] for r in responses)
    pages = [row[0] for row in library.rows("SELECT page FROM doc_chunks ORDER BY page")]
    assert pages == [1, 2], f"each page was stored {len(pages) // 2} times"
    assert len(library.rows("SELECT id FROM chunk_vectors")) == 2
