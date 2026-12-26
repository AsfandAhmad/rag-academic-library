"""Questions on a neighbouring subject are refused because of the passage that answers them."""
import io
import os
import random
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/context.db")

from core.context import OTHER_SUBJECTS, ResearchContext, out_of_scope_reason

MALARIA = ("Malaria is treated with artemisinin-based combination therapy for three days. "
           "Severe malaria is treated with intravenous artesunate in hospital.")
DIABETES = ("Type 2 diabetes is treated with metformin as the first medicine. "
            "Insulin is added when blood glucose stays high after three months.")
TOPIC = "Diabetes treatment"


class SubjectScorer:
    """High when both texts name the same illness, low otherwise."""

    def __init__(self):
        self.calls = 0

    def score(self, query, texts):
        self.calls += 1
        def illness(text):
            return {w for w in ("malaria", "diabetes") if w in text.lower()}
        return [0.9 if illness(query) & illness(t) else 0.001 for t in texts]

    def rerank(self, query, chunks, top_k=5):
        for chunk, score in zip(chunks, self.score(query, [c["text"] for c in chunks])):
            chunk["rerank_score"] = score
        return sorted(chunks, key=lambda c: -c["rerank_score"])[:top_k]


def reason(question, passages, topic=TOPIC):
    scorer = SubjectScorer()
    return out_of_scope_reason(question, ResearchContext(topic=topic), scorer.score, passages), scorer.calls


def test_the_passage_decides():
    refusal, _ = reason("How is malaria treated?", [{"text": MALARIA}, {"text": DIABETES}])
    assert f'"{TOPIC}"' in refusal and "Settings" in refusal
    assert reason("When is a second medicine added?", [{"text": DIABETES}])[0] is None


def test_naming_the_topic_does_not_excuse_an_unrelated_passage():
    assert reason("What is the treatment for malaria?", [{"text": MALARIA}])[0]


@pytest.mark.parametrize("topic", ["", "  "])
def test_no_topic_means_no_model_calls(topic):
    assert reason("How is malaria treated?", [{"text": MALARIA}], topic) == (None, 0)
    assert reason("How is malaria treated?", [], topic) == (None, 0)


def test_the_evidence_check_costs_a_fixed_number_of_calls():
    assert reason("How is it treated?", [{"text": DIABETES}] * 5)[1] == len(OTHER_SUBJECTS) + 2


# ─── HTTP ─────────────────────────────────────────────────
def make_pdf(*pages):
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=(595, 842))
    for text in pages:
        for row, line in enumerate(simpleSplit(text, "Helvetica", 12, 480)):
            pdf.drawString(56, 780 - 16 * row, line)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


@pytest.fixture
def library(monkeypatch, tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import core.guardrails
    import routes.query
    import routes.settings
    import routes.upload
    from core.generator import Generator
    from core.retriever import Retriever
    from db.database import UserRole, engine, init_db
    from routes.auth import get_current_user

    monkeypatch.setattr(routes.upload, "STORAGE_DIR", tmp_path)
    monkeypatch.setenv("VECTOR_BACKEND", "local")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr(Retriever, "_instance", None)
    monkeypatch.setattr(Generator, "_instance", None)
    core.guardrails.reset_rate_limits()
    api = FastAPI()
    for name in ("upload", "query", "settings"):
        api.include_router(getattr(routes, name).router, prefix=f"/{name}")
    user = SimpleNamespace(id=random.randrange(10**6, 10**9), name="Reader", role=UserRole.student)
    api.dependency_overrides[get_current_user] = lambda: user
    with TestClient(api) as client:
        client.portal.call(init_db)
        yield client
        client.portal.call(engine.dispose)


def check_malaria_case(client):
    upload = client.post("/upload/pdf", files={
        "file": ("treatments.pdf", make_pdf(MALARIA, DIABETES), "application/pdf")})
    assert upload.status_code == 200, upload.text

    def ask(question):
        response = client.post("/query/ask", json={"question": question})
        assert response.status_code == 200, response.text
        return response.json()

    assert "artemisinin" in ask("How is malaria treated?")["answer"]

    assert client.put("/settings/research", json={"topic": TOPIC}).status_code == 200
    body = ask("How is malaria treated?")
    assert body["refused"] and body["refusal_reason"] == "out_of_scope"
    assert body["sources"] == [] and TOPIC in body["answer"] and "artemisinin" not in body["answer"]
    body = ask("How is type 2 diabetes treated?")
    assert not body["refused"] and "metformin" in body["answer"]
    assert [s["page"] for s in body["sources"]] == [2]


def test_malaria_question_under_a_diabetes_topic(library, monkeypatch):
    import core.retriever
    import routes.query

    class FakeEmbedder:
        name, dimension = "fake-evidence", 8

        def embed_batch(self, texts):
            return [[1.0] * self.dimension for _ in texts]

        def embed_text(self, text):
            return [1.0] * self.dimension

    scorer = SubjectScorer()
    monkeypatch.setattr(core.retriever, "get_embedder", FakeEmbedder)
    monkeypatch.setattr(routes.query, "get_reranker", lambda: scorer)
    monkeypatch.setattr(routes.query, "get_matcher", lambda: scorer)
    check_malaria_case(library)


@pytest.mark.slow
def test_malaria_question_with_the_real_models(library):
    check_malaria_case(library)
