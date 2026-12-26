"""Hostile or unlucky requests that once caused server errors or left broken data behind."""
import json
import re
import sqlite3
import threading

import pytest

from conftest import PASSWORD, clear_rate_limits

pytestmark = pytest.mark.usefixtures("reset_rate_limits")

BEES = "Honeybees perform the waggle dance to tell nestmates the direction of nectar."
QUESTION = "How do honeybees perform the waggle dance?"
SURROGATE = "caf\ud800e"


def detail(response, *statuses):
    assert response.status_code in statuses, f"{response.status_code}: {response.text[:200]}"
    assert isinstance(response.json()["detail"], str)


def send_json(account, method, path, body):
    """json.dumps keeps the lone surrogate as an escape, which is how a browser can deliver one."""
    return account.client.request(method, path, content=json.dumps(body),
                                  headers={**account.headers, "Content-Type": "application/json"})


# ─── Numbers SQLite cannot hold ───────────────────────────
ID_ROUTES = [
    ("GET", "/upload/{}/preview"), ("GET", "/upload/{}/download"), ("GET", "/upload/docs/{}/download"),
    ("GET", "/upload/{}/pages/1"), ("POST", "/upload/{}/favorite"), ("DELETE", "/upload/{}"),
    ("DELETE", "/upload/docs/{}"), ("GET", "/query/history/{}"), ("DELETE", "/query/history/{}"),
    ("GET", "/figures/{}/image"),
]
HUGE = [2**63, 2**64 + 1, 10**40, -(2**63) - 1]


@pytest.mark.parametrize("number", HUGE)
@pytest.mark.parametrize("method,path", ID_ROUTES)
def test_huge_ids_in_the_address(alice, method, path, number):
    detail(alice.request(method, path.format(number)), 404, 422)


@pytest.mark.parametrize("number", HUGE)
def test_huge_ids_in_the_body(alice, make_pdf, number):
    doc = alice.upload(make_pdf([BEES]), "bees.pdf").json()["document_id"]
    detail(alice.ask(QUESTION, doc_ids=[number]), 404, 422)
    detail(alice.ask(QUESTION, doc_ids=[doc, number]), 404, 422)
    detail(alice.put("/settings/research", json={"doc_ids": [number]}), 404, 422)
    detail(alice.post("/feedback/", json={"query_id": number, "rating": 1}), 404, 422)
    detail(alice.get(f"/upload/{doc}/pages/{number}"), 404, 422)


# ─── Text that cannot be stored as UTF-8 ──────────────────
@pytest.mark.parametrize("field", ["name", "email", "password"])
def test_broken_text_at_registration(client, alice, field):
    clear_rate_limits()
    body = {"email": f"broken-{alice.id}@example.com", "name": "Reader", "password": PASSWORD}
    body[field] = SURROGATE + (body[field] if field != "name" else "")
    response = client.post("/auth/register", content=json.dumps(body), headers={"Content-Type": "application/json"})
    detail(response, 400, 422)


@pytest.mark.parametrize("field", ["username", "password"])
def test_broken_text_at_sign_in(client, alice, field):
    form = {"username": alice.email, "password": PASSWORD}
    form = "&".join(f"{k}={'%ED%A0%80' if k == field else v}" for k, v in form.items())
    response = client.post("/auth/login", content=form, headers={"Content-Type": "application/x-www-form-urlencoded"})
    detail(response, 400, 401, 422)


def test_broken_text_in_a_question(alice, make_pdf):
    alice.upload(make_pdf([BEES]), "bees.pdf")
    detail(send_json(alice, "POST", "/query/ask", {"question": f"{QUESTION} {SURROGATE}"}), 400, 422)
    assert alice.get("/query/history").json() == []


@pytest.mark.parametrize("field,value", [("topic", SURROGATE), ("conditions", SURROGATE), ("subjects", [SURROGATE]),
                                         ("strictness", SURROGATE), ("answer_length", SURROGATE)])
def test_broken_text_in_settings(alice, field, value):
    before = alice.get("/settings/research").json()
    detail(send_json(alice, "PUT", "/settings/research", {field: value}), 400, 422)
    after = alice.get("/settings/research")
    assert after.status_code == 200 and after.json() == before


def test_broken_text_in_feedback(alice, make_pdf):
    alice.upload(make_pdf([BEES]), "bees.pdf")
    query = alice.ask(QUESTION).json()["query_id"]
    detail(send_json(alice, "POST", "/feedback/", {"query_id": query, "rating": 1, "comment": SURROGATE}), 400, 422)


@pytest.mark.parametrize("field", ["filename", "category", "description"])
def test_broken_text_in_an_upload(alice, make_pdf, field):
    """Multipart bodies carry bytes, so the broken character arrives as its three raw bytes."""
    raw = b"caf\xed\xa0\x80e"
    boundary = b"----edge"
    name = raw + b".pdf" if field == "filename" else b"bees.pdf"
    parts = [b'Content-Disposition: form-data; name="file"; filename="' + name +
             b'"\r\nContent-Type: application/pdf\r\n\r\n' + make_pdf([BEES])]
    if field != "filename":
        parts.append(b'Content-Disposition: form-data; name="' + field.encode() + b'"\r\n\r\n' + raw)
    body = b"".join(b"--" + boundary + b"\r\n" + p + b"\r\n" for p in parts) + b"--" + boundary + b"--\r\n"
    response = alice.client.post("/upload/pdf", content=body, headers={
        **alice.headers, "Content-Type": "multipart/form-data; boundary=" + boundary.decode()})
    if response.status_code != 200:
        detail(response, 400, 422)
    listed = alice.get("/upload/my-docs")
    assert listed.status_code == 200
    assert not re.search("[\ud800-\udfff]", json.dumps(listed.json(), ensure_ascii=False))
    assert alice.get("/settings/research/options").status_code == 200


# ─── Deleting a book that is still being indexed ──────────
def rows_left(doc_id):
    from db.database import engine
    with sqlite3.connect(engine.url.database) as conn:
        left = {t: conn.execute(f"SELECT count(*) FROM {t} WHERE doc_id = ?", (doc_id,)).fetchone()[0]
                for t in ("doc_chunks", "figures", "favorite_docs")}
        left["uploaded_docs"] = conn.execute("SELECT count(*) FROM uploaded_docs WHERE id = ?", (doc_id,)).fetchone()[0]
        left["chunk_vectors"] = conn.execute(
            "SELECT count(*) FROM chunk_vectors WHERE id LIKE ?", (f"{doc_id}-%",)).fetchone()[0]
    return {table: count for table, count in left.items() if count}


def test_deleting_a_book_while_it_is_indexed(alice, make_pdf, temp_storage, monkeypatch):
    from core.embedder import Embedder

    indexing, go_on = threading.Event(), threading.Event()
    real = Embedder.embed_batch

    def slow(self, texts):
        vectors = real(self, texts)
        indexing.set()
        assert go_on.wait(30)
        return vectors

    monkeypatch.setattr(Embedder, "embed_batch", slow)
    files = set(temp_storage.rglob("*.p*"))
    result = {}
    upload = threading.Thread(target=lambda: result.update(
        response=alice.upload(make_pdf([BEES], {1: "Figure 1: The waggle dance of honeybees"}), "bees.pdf")))
    upload.start()
    try:
        assert indexing.wait(30)
        doc = alice.get("/upload/my-docs").json()[0]["id"]
        deleted = alice.delete(f"/upload/{doc}")
        # Refusing for now is as good as deleting, as long as the answer is plain.
        assert deleted.status_code in (200, 409), deleted.text
    finally:
        go_on.set()
        upload.join(30)

    if deleted.status_code == 409:
        assert result["response"].status_code == 200
        assert alice.delete(f"/upload/{doc}").status_code == 200
    else:
        detail(result["response"], 400, 404, 409, 410)
    assert alice.get("/upload/my-docs").json() == []
    assert rows_left(doc) == {}
    assert set(temp_storage.rglob("*.p*")) == files, "files of the deleted book were left behind"
    monkeypatch.undo()
    assert alice.ask(QUESTION).json()["refusal_reason"] == "empty_library"
