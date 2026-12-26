"""Ids and text that the database cannot store, through the real app with fake models."""
import json
import sqlite3

import pytest

from db.database import engine

pytestmark = pytest.mark.usefixtures("reset_rate_limits")

BEES = ["Honeybees perform the waggle dance to tell nestmates the direction of nectar."]
QUESTION = "Why do honeybees perform the waggle dance?"
BROKEN = "bees \ud800 and flowers"


@pytest.fixture
def bees(alice, make_pdf):
    response = alice.upload(make_pdf(BEES), "bees.pdf")
    assert response.status_code == 200, response.text
    return response.json()["document_id"]


def send(account, method, url, body):
    """json= of the test client cannot carry a lone surrogate; the escape in raw JSON can."""
    return account.client.request(method, url, content=json.dumps(body),
                                  headers={**account.headers, "Content-Type": "application/json"})


@pytest.mark.parametrize("number", [2**63, 2**64, 10**40, 0, -1, -2**70])
@pytest.mark.parametrize("method,url", [
    ("GET", "/upload/{}/preview"), ("GET", "/upload/{}/pages/1"), ("GET", "/upload/{}/download"),
    ("GET", "/upload/docs/{}/download"), ("POST", "/upload/{}/favorite"), ("DELETE", "/upload/{}"),
    ("DELETE", "/upload/docs/{}"), ("GET", "/query/history/{}"), ("DELETE", "/query/history/{}"),
    ("GET", "/figures/{}/image"),
])
def test_impossible_ids_are_not_found(alice, method, url, number):
    response = alice.request(method, url.format(number))
    assert response.status_code == 404 and isinstance(response.json()["detail"], str)


@pytest.mark.parametrize("number", [2**63, 10**40, -2**70])
def test_impossible_ids_in_bodies(alice, bees, number):
    assert alice.get(f"/upload/{bees}/pages/{number}").status_code == 404
    assert alice.ask(QUESTION, doc_ids=[number]).status_code == 404
    assert alice.ask(QUESTION, doc_ids=[bees, number]).status_code == 404
    assert alice.put("/settings/research", json={"doc_ids": [number]}).status_code == 404
    assert alice.post("/feedback/", json={"query_id": number, "rating": 1}).status_code in (404, 422)


@pytest.mark.parametrize("method,url,body", [
    ("POST", "/query/ask", {"question": BROKEN}),
    ("PUT", "/settings/research", {"topic": BROKEN}),
    ("PUT", "/settings/research", {"conditions": BROKEN}),
    ("PUT", "/settings/research", {"subjects": [BROKEN]}),
    ("PUT", "/settings/research", {"strictness": BROKEN}),
    ("POST", "/feedback/", {"query_id": 1, "rating": 1, "comment": BROKEN}),
    ("POST", "/auth/register", {"email": "x@example.com", "name": "\ud800", "password": "Correct-Horse-42"}),
    ("POST", "/auth/register", {"email": "\ud800@example.com", "name": "X", "password": "Correct-Horse-42"}),
    ("POST", "/auth/register", {"email": "x@example.com", "name": "X", "password": "Correct-Horse-\ud800"}),
])
def test_broken_characters_are_refused_and_not_saved(alice, bees, method, url, body):
    before = alice.get("/settings/research").json()
    response = send(alice, method, url, body)
    assert response.status_code in (400, 422), response.text
    assert isinstance(response.json()["detail"], str)
    assert alice.get("/settings/research").json() == before
    assert alice.ask(QUESTION).json()["refused"] is False


@pytest.mark.parametrize("field", ["category", "description", "filename"])
def test_broken_characters_in_the_upload_form(alice, make_pdf, field):
    """A form may name its own charset, and utf-7 can spell half a character."""
    values = {"category": "Bees", "description": "Notes", "filename": "bees.pdf"}
    values[field] = "+2AA-" + values[field]
    head = "".join(f'--b\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{values[k]}\r\n' for k in ("category", "description"))
    head += f'--b\r\nContent-Disposition: form-data; name="file"; filename="{values["filename"]}"\r\nContent-Type: application/pdf\r\n\r\n'
    response = alice.client.post("/upload/pdf", content=head.encode() + make_pdf(BEES) + b"\r\n--b--\r\n", headers={
        **alice.headers, "Content-Type": "multipart/form-data; boundary=b; charset=utf-7"})
    assert response.status_code == (200 if field == "filename" else 422), response.text
    assert alice.get("/upload/my-docs").status_code == 200


def test_settings_saved_with_a_broken_character_still_work(alice, bees):
    saved = {"topic": "", "conditions": "Keep it short\ud800", "subjects": [], "doc_ids": []}
    conn = sqlite3.connect(engine.url.database)
    with conn:
        conn.execute("INSERT OR REPLACE INTO research_settings (user_id, data) VALUES (?, ?)", (alice.id, json.dumps(saved)))
    conn.close()
    assert alice.get("/settings/research").json()["conditions"] == "Keep it short"
    assert alice.ask(QUESTION).json()["refused"] is False
