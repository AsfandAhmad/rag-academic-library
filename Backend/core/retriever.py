"""Hybrid search: dense vectors (Pinecone or local) fused with SQLite keyword search over DocChunk."""
from contextlib import contextmanager
from typing import Dict, List
import os
import sqlite3
import threading
import time

import numpy as np

from core.citations import STOPWORDS, words
from core.embedder import get_embedder
from db.database import engine

CANDIDATES = 20   # taken from each of the two searches
RRF_K = 60        # standard reciprocal rank fusion constant


class RetrieverError(Exception):
    """The vector service failed; the message is safe to show to users."""


@contextmanager
def _database():
    """Own short-lived connection, so searches can run in worker threads."""
    conn = sqlite3.connect(engine.url.database, timeout=30)
    try:
        _ensure_schema(conn)
        with conn:
            yield conn
    finally:
        conn.close()


def _ensure_schema(conn):
    ready = conn.execute(
        "SELECT count(*) FROM sqlite_master WHERE name IN "
        "('chunk_vectors', 'chunk_fts', 'chunk_fts_insert', 'chunk_fts_delete')").fetchone()[0]
    if ready == 4:
        return
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS chunk_vectors (id TEXT PRIMARY KEY, model TEXT NOT NULL, vector BLOB NOT NULL);
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_fts USING fts5(id UNINDEXED, text, tokenize='porter unicode61');
        CREATE TRIGGER IF NOT EXISTS chunk_fts_insert AFTER INSERT ON doc_chunks
            BEGIN INSERT INTO chunk_fts (id, text) VALUES (new.id, new.text); END;
        CREATE TRIGGER IF NOT EXISTS chunk_fts_delete AFTER DELETE ON doc_chunks
            BEGIN DELETE FROM chunk_fts WHERE id = old.id; END;
        DELETE FROM chunk_fts;
        INSERT INTO chunk_fts (id, text) SELECT id, text FROM doc_chunks;
        COMMIT;
    """)


def _marks(items) -> str:
    return ",".join("?" * len(items))


def _to_blobs(vectors) -> List[bytes]:
    matrix = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return [row.tobytes() for row in matrix / np.where(norms == 0, 1, norms)]


class LocalStore:
    """Normalised vectors in SQLite, compared with numpy."""

    def add(self, chunks: List[Dict]):
        embedder = get_embedder()
        blobs = _to_blobs(embedder.embed_batch([c["text"] for c in chunks]))
        with _database() as conn:
            conn.executemany("INSERT OR REPLACE INTO chunk_vectors VALUES (?, ?, ?)",
                             [(c["id"], embedder.name, b) for c, b in zip(chunks, blobs)])

    def search(self, query: str, top_k: int, user_id: int, doc_ids: List[int]) -> List[str]:
        embedder = get_embedder()
        sql = f"""SELECT c.id, c.text, v.vector FROM doc_chunks c
                  LEFT JOIN chunk_vectors v ON v.id = c.id AND v.model = ?
                  WHERE c.user_id = ? AND c.doc_id IN ({_marks(doc_ids)})"""
        args = (embedder.name, user_id, *doc_ids)
        with _database() as conn:
            rows = conn.execute(sql, args).fetchall()
        # Chunks indexed under Pinecone or another model get their local vector on first use.
        missing = [{"id": r[0], "text": r[1]} for r in rows if r[2] is None]
        if missing:
            self.add(missing)
            with _database() as conn:
                rows = conn.execute(sql, args).fetchall()
        rows = [r for r in rows if r[2] is not None]
        if not rows:
            return []
        matrix = np.frombuffer(b"".join(r[2] for r in rows), dtype=np.float32).reshape(len(rows), -1)
        target = np.frombuffer(_to_blobs([embedder.embed_text(query)])[0], dtype=np.float32)
        return [rows[i][0] for i in np.argsort(-(matrix @ target), kind="stable")[:top_k]]

    def delete(self, ids: List[str]):
        with _database() as conn:
            conn.executemany("DELETE FROM chunk_vectors WHERE id = ?", [(i,) for i in ids])


class PineconeStore:
    def __init__(self):
        from pinecone import Pinecone, ServerlessSpec
        name = os.getenv("PINECONE_INDEX_NAME", "rag-library")
        client = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
        if name not in [i.name for i in client.list_indexes()]:
            client.create_index(
                name=name, dimension=get_embedder().dimension, metric="cosine",
                spec=ServerlessSpec(cloud="aws", region=os.getenv("PINECONE_REGION", "us-east-1")))
            time.sleep(5)
        self.index = client.Index(name)

    def add(self, chunks: List[Dict]):
        embeddings = get_embedder().embed_batch([c["text"] for c in chunks])
        vectors = [{"id": c["id"], "values": v, "metadata": c["metadata"]} for c, v in zip(chunks, embeddings)]
        for i in range(0, len(vectors), 100):
            self.index.upsert(vectors=vectors[i:i + 100])

    def search(self, query: str, top_k: int, user_id: int, doc_ids: List[int]) -> List[str]:
        results = self.index.query(
            vector=get_embedder().embed_text(query), top_k=top_k, include_metadata=False,
            filter={"user_id": {"$eq": user_id}, "doc_id": {"$in": doc_ids}})
        return [m["id"] for m in results["matches"]]

    def delete(self, ids: List[str]):
        for i in range(0, len(ids), 1000):
            self.index.delete(ids=ids[i:i + 1000])


class Retriever:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        backend = os.getenv("VECTOR_BACKEND") or ("pinecone" if os.getenv("PINECONE_API_KEY") else "local")
        if backend not in ("pinecone", "local"):
            raise ValueError("VECTOR_BACKEND must be 'pinecone' or 'local'")
        self.backend = backend
        self.store = self._guard(PineconeStore) if backend == "pinecone" else LocalStore()
        print(f"✅ Vector backend: {backend}")

    @classmethod
    def get_instance(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
        return cls._instance

    def _guard(self, call, *args):
        """Turn failures of the remote service into one clear error."""
        if self.backend == "local":
            return call(*args)
        try:
            return call(*args)
        except Exception as exc:
            print(f"❌ Pinecone failed: {type(exc).__name__}: {exc}")
            raise RetrieverError("The search service is not available right now. Please try again later.") from exc

    def upsert_chunks(self, chunks: List[Dict]) -> List[str]:
        """Embed and store vectors. The caller saves the matching DocChunk rows."""
        self._guard(self.store.add, chunks)
        with _database():
            pass  # keyword index and its triggers exist before the DocChunk rows arrive
        return [c["id"] for c in chunks]

    def search(self, query: str, user_id: int, doc_ids: List[int], top_k: int = 30) -> List[Dict]:
        """Best chunks from this user's allowed documents, by fused dense and keyword rank."""
        if not doc_ids:
            return []
        user_id, doc_ids = int(user_id), [int(i) for i in doc_ids]
        rankings = [
            self._guard(self.store.search, query, CANDIDATES, user_id, doc_ids),
            self.keyword_search(query, CANDIDATES, user_id, doc_ids),
        ]
        fused: Dict[str, float] = {}
        for ranking in rankings:
            for rank, chunk_id in enumerate(ranking, 1):
                fused[chunk_id] = fused.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
        return self._load(fused, user_id, doc_ids)[:top_k]

    def keyword_search(self, query: str, top_k: int, user_id: int, doc_ids: List[int]) -> List[str]:
        terms = list(dict.fromkeys(w.lower() for w in words(query) if w.lower() not in STOPWORDS))[:40]
        if not terms:
            return []
        with _database() as conn:
            rows = conn.execute(
                f"""SELECT c.id FROM chunk_fts f JOIN doc_chunks c ON c.id = f.id
                    WHERE chunk_fts MATCH ? AND c.user_id = ? AND c.doc_id IN ({_marks(doc_ids)})
                    ORDER BY bm25(chunk_fts) LIMIT ?""",
                (" OR ".join(f'"{t}"' for t in terms), user_id, *doc_ids, top_k)).fetchall()
        return [r[0] for r in rows]

    def _load(self, fused: Dict[str, float], user_id: int, doc_ids: List[int]) -> List[Dict]:
        """Read text from our own database, which also re-checks ownership of whatever the vector store returned."""
        if not fused:
            return []
        ids = list(fused)
        with _database() as conn:
            rows = conn.execute(
                f"""SELECT c.id, c.doc_id, d.filename, c.page, c.chunk_index, c.text
                    FROM doc_chunks c JOIN uploaded_docs d ON d.id = c.doc_id AND d.user_id = c.user_id
                    WHERE c.id IN ({_marks(ids)}) AND c.user_id = ? AND c.doc_id IN ({_marks(doc_ids)})""",
                (*ids, user_id, *doc_ids)).fetchall()
        found = [dict(zip(("id", "doc_id", "filename", "page", "chunk", "text"), r), score=fused[r[0]]) for r in rows]
        return sorted(found, key=lambda c: c["score"], reverse=True)

    def delete_by_ids(self, ids: List[str]):
        if ids:
            self._guard(self.store.delete, ids)


def get_retriever() -> Retriever:
    return Retriever.get_instance()
