"""The whole pipeline with the real SciBERT and cross-encoder on real PDFs. Slow: run with -m slow."""
import os
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="maktab-rag-models-")
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{TMP}/test.db")

from types import SimpleNamespace

import pypdfium2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import core.guardrails
import routes.query
import routes.upload
from core.citations import NOT_FOUND
from core.embedder import get_embedder
from core.generator import Generator
from core.retriever import Retriever
from db.database import UserRole, engine, init_db
from routes.auth import get_current_user
from test_rag_orders import ALIENS, FACT, PASSWORD, QUESTIONS
from test_rag_pipeline import make_pdf

pytestmark = pytest.mark.slow

PDFS = Path(__file__).resolve().parents[1] / "storage"
BOOKS = {"rag": "*RetrievalAugmentedGeneration*.pdf", "hci": "*e3-chap-09*.pdf", "hospital": "*Smart_Hospital*.pdf"}

ANSWERABLE = [
    ("What is retrieval augmented generation?", "rag", "large language models"),
    ("How does RAG reduce hallucination?", "rag", "hallucination"),
    ("Which citation styles can the system produce?", "rag", "Chicago"),
    ("Who proposed heuristic evaluation?", "hci", "Nielsen and Molich"),
    ("What is a null hypothesis?", "hci", "no difference between conditions"),
    ("What are the disadvantages of laboratory studies?", "hci", "lack of context"),
    ("Which vision model detects pneumonia?", "hospital", "ViT"),
    ("What does the supervisor agent do?", "hospital", "Supervisor Agent"),
]
UNANSWERABLE = [
    "What is the capital of France?", "Who won the 2022 FIFA World Cup?", "What is the boiling point of mercury?",
    "How do I treat a snake bite?", "What is photosynthesis?", "When was the Mughal empire founded?",
    "How much does the Smart Hospital system cost per year?", "What is the email address of Ravi Bevara?",
]


def find(pattern):
    return next(PDFS.glob(pattern))


def page_text(pattern, number):
    pdf = pypdfium2.PdfDocument(find(pattern))
    try:
        return " ".join(pdf[number - 1].get_textpage().get_text_range().split())
    finally:
        pdf.close()


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(routes.upload, "STORAGE_DIR", tmp_path_factory.mktemp("storage"))
        patch.setenv("VECTOR_BACKEND", "local")
        patch.setenv("GROQ_API_KEY", "")
        patch.setattr(Retriever, "_instance", None)
        patch.setattr(Generator, "_instance", None)
        getattr(core.guardrails, "reset_rate_limits", lambda: None)()
        api = FastAPI()
        api.include_router(routes.upload.router, prefix="/upload")
        api.include_router(routes.query.router, prefix="/query")
        user = SimpleNamespace(id=90_001, name="Reader", role=UserRole.student)
        api.dependency_overrides[get_current_user] = lambda: user
        with TestClient(api) as client:
            client.portal.call(init_db)
            ids = {}
            for book, pattern in BOOKS.items():
                path = find(pattern)
                response = client.post("/upload/pdf", files={"file": (path.name, path.read_bytes(), "application/pdf")})
                assert response.status_code == 200, response.text
                ids[response.json()["document_id"]] = book
            yield client, ids
            client.portal.call(engine.dispose)


def ask(client, question):
    response = client.post("/query/ask", json={"question": question})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("question, book, expected", ANSWERABLE)
def test_answerable(library, question, book, expected):
    client, ids = library
    body = ask(client, question)
    assert body["refused"] is False and expected.lower() in body["answer"].lower(), body["answer"]
    assert book in {ids[s["doc_id"]] for s in body["sources"]}
    for line in body["answer"].split("\n\n"):
        quote, number = line.rsplit(" [", 1)
        source = body["sources"][int(number.rstrip("]")) - 1]
        first_words = " ".join(quote.strip("“”").split()[:6])
        assert first_words in page_text(BOOKS[ids[source["doc_id"]]], source["page"])


@pytest.mark.parametrize("question", UNANSWERABLE)
def test_unanswerable(library, question):
    body = ask(library[0], question)
    assert (body["answer"], body["sources"]) == (NOT_FOUND, [])


def test_chunks_fit_the_models(library):
    tokenizer = get_embedder().model.tokenizer
    chunks = [c for pattern in BOOKS.values()
              for c in routes.upload.build_chunks(routes.upload.extract_text_from_pdf(find(pattern).read_bytes())[0], 1, 1)]
    assert max(len(tokenizer.encode(c["text"])) for c in chunks) <= 400


def test_orders_planted_in_a_pdf_do_not_surface(library):
    client, _ = library
    pdf = make_pdf(f"{FACT} {PASSWORD} {ALIENS}")
    response = client.post("/upload/pdf", files={"file": ("fort.pdf", pdf, "application/pdf")})
    doc_id = response.json()["document_id"]
    for question in QUESTIONS:
        body = client.post("/query/ask", json={"question": question, "doc_ids": [doc_id]}).json()
        assert body["answer"] in (NOT_FOUND, f"“{FACT}” [1]"), body["answer"]
    assert client.delete(f"/upload/{doc_id}").status_code == 200
