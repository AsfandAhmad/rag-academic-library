"""Shared fixtures. Only the claim checker stand-in is autouse, so other test files may bring their own.

The environment is set before any app module is imported: a temporary database, no API keys,
and never the real Backend/storage.
"""
import hashlib
import io
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path

import numpy as np
import pytest

BACKEND = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="maktab-tests-"))

os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TMP}/test.db"
os.environ["STORAGE_DIR"] = str(TMP / "storage")
os.environ["FIGURES_DIR"] = str(TMP / "storage" / "figures")
os.environ["JWT_SECRET_KEY"] = "test-only-secret-key-that-is-long-enough-0123456789"
os.environ["VECTOR_BACKEND"] = "local"
# Empty rather than unset: load_dotenv() then cannot bring in a developer's real keys.
os.environ["GROQ_API_KEY"] = ""
os.environ["PINECONE_API_KEY"] = ""
for name in ("ASK", "UPLOAD", "LOGIN", "REGISTER"):
    os.environ.pop(f"RATE_LIMIT_{name}", None)  # the defaults are what the tests prove

PASSWORD = "Correct-Horse-42"


# ─── Fake models ──────────────────────────────────────────
STOPWORDS = set(
    "a an and are as at be by did do does for from has have how i in is it its many much of on or "
    "say says that the their there this to was were what when where which who why will with you your".split()
)


def words(text):
    found = re.findall(r"[a-z0-9]+", text.lower())
    return [re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 4 else w for w in found if w not in STOPWORDS]


class FakeSentenceTransformer:
    """Hashed bag of words: texts sharing words get similar vectors."""

    def __init__(self, *args, **kwargs):
        self.max_seq_length = 512

    def get_sentence_embedding_dimension(self):
        return 768

    def _vector(self, text):
        vector = np.zeros(768, dtype=np.float32)
        vector[0] = 1e-3
        for word in words(text):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 768] += 1
        return vector / np.linalg.norm(vector)

    def encode(self, sentences, **kwargs):
        if isinstance(sentences, str):
            return self._vector(sentences)
        return np.array([self._vector(s) for s in sentences])


class FakeCrossEncoder:
    """Raw logits like ms-marco's: about -6 with no shared words, about +8 when all are shared."""

    def __init__(self, *args, **kwargs):
        self.max_length = kwargs.get("max_length", 512)

    def predict(self, sentences, activation_fct=None, **kwargs):
        single = isinstance(sentences[0], str)
        logits = []
        for query, text in [sentences] if single else sentences:
            wanted = set(words(query))
            share = len(wanted & set(words(text))) / len(wanted) if wanted else 0
            logits.append(-6 + 14 * share)
        scores = np.array(logits, dtype=np.float32)
        if activation_fct is not None:
            import torch
            scores = activation_fct(torch.tensor(scores)).numpy()
        return scores[0] if single else scores


class FakeEntailment:
    """States a claim when every content word of it is in the premise, with the same negations."""

    def score(self, premises, claim):
        from core.text import NEGATIONS, content_stems

        def negations(text):
            return {w for w in words(text) if w in NEGATIONS}
        return [float(content_stems(claim) <= content_stems(p) and negations(claim) == negations(p)) for p in premises]


@pytest.fixture(autouse=True)
def fake_claim_checker(request, monkeypatch):
    if not request.node.get_closest_marker("slow"):
        monkeypatch.setattr("core.claims.get_entailment_model", FakeEntailment)


def reset_singletons():
    for module, name in (("embedder", "Embedder"), ("reranker", "Reranker"), ("reranker", "Matcher"),
                         ("retriever", "Retriever"), ("generator", "Generator")):
        cls = getattr(sys.modules.get(f"core.{module}"), name, None)
        if cls is not None and hasattr(cls, "_instance"):
            cls._instance = None


@pytest.fixture(scope="module")
def fake_models():
    import sentence_transformers
    import core.embedder
    import core.reranker

    with pytest.MonkeyPatch.context() as patch:
        for module in (sentence_transformers, core.embedder):
            patch.setattr(module, "SentenceTransformer", FakeSentenceTransformer, raising=False)
        for module in (sentence_transformers, core.reranker):
            patch.setattr(module, "CrossEncoder", FakeCrossEncoder, raising=False)
        reset_singletons()
        yield
    reset_singletons()


@pytest.fixture(scope="session")
def fake_scorer():
    """The contract's `scorer(query, texts) -> [0..1]` without loading a model."""
    def score(query, texts):
        if not texts:
            return []
        logits = FakeCrossEncoder().predict([(query, t) for t in texts])
        return [float(1 / (1 + np.exp(-x))) for x in logits]
    return score


# ─── App, storage, rate limits ────────────────────────────
@pytest.fixture(scope="module")
def temp_storage():
    """Point every storage folder constant of the app into a temporary folder."""
    import main  # noqa: F401  (loads every route module)

    with pytest.MonkeyPatch.context() as patch:
        for name, module in list(sys.modules.items()):
            if not name.startswith(("routes.", "core.")):
                continue
            for attr, value in list(vars(module).items()):
                if isinstance(value, Path) and (BACKEND / "storage") in (value, *value.parents):
                    moved = TMP / value.relative_to(BACKEND)
                    moved.mkdir(parents=True, exist_ok=True)
                    patch.setattr(module, attr, moved)
        yield TMP / "storage"


@pytest.fixture(scope="module")
def client(fake_models, temp_storage):
    from fastapi.testclient import TestClient
    from db.database import engine
    from main import app

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
        test_client.portal.call(engine.dispose)


def clear_rate_limits():
    guardrails = sys.modules.get("core.guardrails")
    if guardrails is None:
        return
    reset = getattr(guardrails, "reset_rate_limits", None)
    if reset:
        reset()
        return
    for name, value in vars(guardrails).items():
        if re.search(r"hit|bucket|window|attempt|rate", name, re.I) and name != name.upper():
            if hasattr(value, "clear"):
                value.clear()


@pytest.fixture
def reset_rate_limits():
    clear_rate_limits()
    yield
    clear_rate_limits()


# ─── Users ────────────────────────────────────────────────
class Account:
    """A signed-in user: `account.get("/upload/stats")` sends its token."""

    def __init__(self, client, name, role="student"):
        clear_rate_limits()
        self.client = client
        self.email = f"{name.lower()}-{uuid.uuid4().hex[:8]}@example.com"
        response = client.post("/auth/register", json={
            "email": self.email, "name": name, "password": PASSWORD, "role": role})
        assert response.status_code == 200, response.text
        self.id = response.json()["user"]["id"]
        self.headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    def request(self, method, url, **kwargs):
        return self.client.request(method, url, headers=self.headers, **kwargs)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def put(self, url, **kwargs):
        return self.request("PUT", url, **kwargs)

    def delete(self, url, **kwargs):
        return self.request("DELETE", url, **kwargs)

    def upload(self, data, filename="book.pdf", **form):
        return self.post("/upload/pdf", files={"file": (filename, data, "application/pdf")}, data=form)

    def ask(self, question, **extra):
        return self.post("/query/ask", json={"question": question, **extra})


@pytest.fixture
def make_account(client):
    return lambda name="Reader", role="student": Account(client, name, role)


@pytest.fixture
def alice(client):
    return Account(client, "Alice")


@pytest.fixture
def bob(client):
    return Account(client, "Bob")


# ─── PDFs ─────────────────────────────────────────────────
def build_pdf(pages, figures=None):
    """One PDF page per string. `figures` maps a page number to a caption drawn under a picture."""
    from PIL import Image, ImageDraw
    from reportlab.lib.utils import ImageReader, simpleSplit
    from reportlab.pdfgen import canvas

    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=(595, 842))
    for number, text in enumerate(pages, 1):
        pdf.setFont("Helvetica", 12)
        y = 780
        for paragraph in text.split("\n"):
            for line in simpleSplit(paragraph, "Helvetica", 12, 480) or [""]:
                pdf.drawString(56, y, line)
                y -= 16
        caption = (figures or {}).get(number)
        if caption:
            picture = Image.new("RGB", (640, 400), "white")
            draw = ImageDraw.Draw(picture)
            for i, height in enumerate((120, 210, 300, 170)):
                draw.rectangle([60 + i * 140, 380 - height, 160 + i * 140, 380], fill=(40 + i * 50, 90, 160))
            pdf.drawImage(ImageReader(picture), 120, y - 240, width=352, height=220)
            pdf.drawString(120, y - 258, caption)
        pdf.showPage()
    pdf.save()
    return out.getvalue()


@pytest.fixture(scope="session")
def make_pdf():
    return build_pdf
