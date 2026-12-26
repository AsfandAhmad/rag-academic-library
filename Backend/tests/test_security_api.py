"""Sign-in, errors, headers and rate limits through the real app with a temporary database."""
import os
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{tempfile.mkdtemp(prefix='maktab-security-')}/test.db")

from fastapi.testclient import TestClient
from jose import jwt

from core import guardrails
from routes import auth

PASSWORD = "long enough 1"
ORIGIN = {"Origin": "http://localhost:3000"}


@pytest.fixture(scope="module")
def client():
    from db.database import engine
    from main import app

    if not any(r.path == "/test-crash" for r in app.routes):
        @app.get("/test-crash")
        async def crash():
            raise RuntimeError("secret internal path /srv/keys")

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
        test_client.portal.call(engine.dispose)
    app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") != "/test-crash"]


@pytest.fixture(autouse=True)
def fresh_limits():
    guardrails.reset_rate_limits()
    yield
    guardrails.reset_rate_limits()


def new_email(prefix="sec"):
    return f"{prefix}-{uuid.uuid4().hex[:8]}@example.com"


def register(client, **changes):
    body = {"email": new_email(), "name": "Sara", "password": PASSWORD, **changes}
    return client.post("/auth/register", json=body)


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", data={"username": email, "password": password})


def add_user(client, email, hashed):
    """An account as an older version of the app could have stored it."""
    from db.database import AsyncSessionLocal, User

    async def insert():
        async with AsyncSessionLocal() as db:
            user = User(email=email, name="Old", hashed_password=hashed)
            db.add(user)
            await db.commit()
            return user.id
    return client.portal.call(insert)


def assert_plain(response, status):
    assert response.status_code == status, response.text
    body = response.json()
    assert list(body) == ["detail"] and isinstance(body["detail"], str)
    assert body["detail"][0].isupper()
    for internal in ("Traceback", "secret", "/srv", "value_error", "Value error", "loc", "pydantic", "sqlalchemy"):
        assert internal not in body["detail"]
    return body["detail"]


def bearer(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# ─── Registration ─────────────────────────────────────────
@pytest.mark.parametrize("role", ["student", "faculty"])
def test_students_and_faculty_can_register(client, role):
    response = register(client, role=role)
    assert response.status_code == 200 and response.json()["user"]["role"] == role


def test_nobody_can_register_as_admin(client):
    email = new_email()
    assert_plain(register(client, email=email, role="admin"), 403)
    assert login(client, email).status_code == 401


@pytest.mark.parametrize("change", [
    {"password": "short"}, {"password": "a" * 73}, {"password": "\u06a9" * 37}, {"password": "null\x00byte!"},
    {"name": "   "}, {"name": "x" * 101}, {"email": "not-an-email"}, {"role": "owner"}, {"password": None},
])
def test_bad_registration_gets_a_plain_message(client, change):
    detail = assert_plain(register(client, **change), 422)
    if "password" in change and change["password"]:
        assert change["password"] not in detail


def test_name_is_trimmed_and_email_ignores_capitals(client):
    email = new_email("Mixed.Case")
    created = register(client, email=email, name="  Sara \n Khan ")
    assert created.json()["user"]["name"] == "Sara Khan"
    assert created.json()["user"]["email"] == email.lower()
    assert login(client, email.upper()).status_code == 200
    assert_plain(register(client, email=email.swapcase()), 400)


def test_older_mixed_case_accounts_keep_working(client):
    email = new_email("Older.User")
    old_id = add_user(client, email, auth.hash_password(PASSWORD))
    for spelling in (email, email.lower(), email.upper()):
        assert login(client, spelling).json()["user"]["id"] == old_id
    assert_plain(register(client, email=email.lower()), 400)


def test_two_older_accounts_differing_only_in_case(client):
    email = new_email("Twin")
    first = add_user(client, email, auth.hash_password("first password"))
    second = add_user(client, email.lower(), auth.hash_password("second password"))
    assert login(client, email, "first password").json()["user"]["id"] == first
    assert login(client, email.lower(), "second password").json()["user"]["id"] == second


# ─── Passwords ────────────────────────────────────────────
def test_72_byte_limit_counts_bytes(client):
    password = "\u06a9" * 36
    created = register(client, password=password)
    assert created.status_code == 200
    email = created.json()["user"]["email"]
    assert login(client, email, password).status_code == 200
    assert login(client, email, password[:-1]).status_code == 401


def test_hashes_made_by_the_old_truncation_still_match():
    long_password = "\u06a9b" * 50
    old_hash = auth.pwd_context.hash(long_password[:72])
    assert auth.verify_password(long_password, old_hash)


def test_login_without_a_usable_hash(client):
    google_only, damaged = new_email(), new_email()
    add_user(client, google_only, None)
    add_user(client, damaged, "not-a-hash")
    for email in (google_only, damaged):
        for password in ("anything", "x\x00y", ""):
            assert login(client, email, password).status_code in (401, 422)


def test_login_does_not_reveal_whether_an_account_exists(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "1000/60")
    email = register(client).json()["user"]["email"]
    known, unknown = [], []
    for _ in range(5):
        for address, times in ((email, known), (new_email(), unknown)):
            start = time.perf_counter()
            response = login(client, address, "wrong password")
            times.append(time.perf_counter() - start)
            assert assert_plain(response, 401) == "Invalid email or password"
    ratio = statistics.median(unknown) / statistics.median(known)
    assert 0.5 < ratio < 2


# ─── Tokens and the secret ────────────────────────────────
@pytest.mark.parametrize("claims, key", [
    ({"sub": "1"}, "changeme"),
    ({"sub": "1"}, "your_super_secret_key_change_this"),
    ({"sub": "abc"}, None),
    ({"sub": "1", "exp": 1}, None),
    ({"role": "admin"}, None),
    ({"sub": str(10**9)}, None),
])
def test_bad_tokens_are_refused(client, claims, key):
    register(client)
    token = jwt.encode(claims, key or auth.SECRET_KEY, algorithm="HS256")
    assert_plain(client.get("/auth/me", headers={"Authorization": f"Bearer {token}"}), 401)


def test_role_comes_from_the_database_not_the_token(client):
    user = register(client).json()["user"]
    forged = auth.create_token({"sub": str(user["id"]), "role": "admin"})
    response = client.get("/feedback/stats", headers={"Authorization": f"Bearer {forged}"})
    assert_plain(response, 403)


def start_app(tmp_path, code="import main; from routes.auth import SECRET_KEY; print('KEY=' + SECRET_KEY)", **env):
    inherited = {k: v for k, v in os.environ.items() if k not in ("APP_ENV", "JWT_SECRET_KEY", "DATABASE_URL")}
    return subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=110,
        env={**inherited, "DATABASE_URL": f"sqlite+aiosqlite:///{tmp_path}/x.db", "PYTHONDONTWRITEBYTECODE": "1", **env},
    )


def test_published_secrets_are_refused(monkeypatch, caplog):
    for environment in ("", "production", "prod"):
        monkeypatch.setenv("APP_ENV", environment)
        for secret in ("", "  ", "changeme", "CHANGEME", "your_super_secret_key_change_this"):
            monkeypatch.setenv("JWT_SECRET_KEY", secret)
            with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
                auth.load_secret()
    monkeypatch.setenv("JWT_SECRET_KEY", "r" * 48)
    assert auth.load_secret() == "r" * 48

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("JWT_SECRET_KEY", "changeme")
    first, second = auth.load_secret(), auth.load_secret()
    assert first != second and len(first) >= 48
    assert "temporary key" in caplog.text


def test_example_file_has_no_usable_secret():
    line = next(l for l in (BACKEND / ".env.example").read_text().splitlines() if l.startswith("JWT_SECRET_KEY"))
    assert line.split("=", 1)[1].strip().lower() in auth.PUBLIC_SECRETS


def test_server_refuses_to_start_without_a_secret(tmp_path):
    result = start_app(tmp_path, APP_ENV="production", JWT_SECRET_KEY="")
    assert result.returncode != 0 and "JWT_SECRET_KEY is missing" in result.stderr


def test_env_file_is_read_before_the_routes(tmp_path):
    """The .env used to be loaded after routes.auth, so its secret was ignored."""
    code = (
        "import dotenv, os\n"
        "dotenv.load_dotenv = lambda **k: os.environ.update(JWT_SECRET_KEY='from-the-env-file-' + 'x' * 30)\n"
        "import main; from routes.auth import SECRET_KEY; print('KEY=' + SECRET_KEY)"
    )
    result = start_app(tmp_path, code)
    assert "KEY=from-the-env-file-" in result.stdout, result.stderr[-500:]


# ─── Errors and headers ───────────────────────────────────
def test_crash_is_plain_and_readable_by_the_browser(client):
    response = client.get("/test-crash", headers=ORIGIN)
    assert_plain(response, 500)
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("method, path, status", [
    ("GET", "/nowhere", 404), ("PUT", "/auth/login", 405), ("GET", "/auth/me", 401), ("POST", "/auth/login", 422),
])
def test_framework_errors_are_plain(client, method, path, status):
    assert_plain(client.request(method, path), status)


def test_broken_json_is_plain(client):
    response = client.post("/auth/register", content="{oops", headers={"Content-Type": "application/json"})
    assert_plain(response, 422)


def test_large_bodies_are_refused(client):
    assert_plain(client.post("/auth/register", content=b"x" * (1024 * 1024 + 1)), 413)
    assert "20 MB" in assert_plain(client.post("/upload/pdf", content=b"x" * (22 * 1024 * 1024), headers=ORIGIN), 413)


def test_large_body_without_a_length_is_refused(client):
    def chunks():
        for _ in range(20):
            yield b"x" * 100_000
    response = client.post("/auth/register", content=chunks(), headers={"Content-Type": "application/json"})
    assert_plain(response, 413)


def test_security_headers_and_origins(client):
    response = client.get("/health", headers=ORIGIN)
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert "access-control-allow-origin" not in client.get("/health", headers={"Origin": "http://evil.example"}).headers
    assert "content-security-policy" not in client.get("/docs").headers


# ─── Rate limits through the app ──────────────────────────
def test_login_limit(client):
    statuses = [login(client, new_email(), "wrong password").status_code for _ in range(11)]
    assert statuses == [401] * 10 + [429]
    response = client.post("/auth/login", data={"username": "a@b.co", "password": "x"},
                           headers={**ORIGIN, "X-Forwarded-For": "1.2.3.4"})
    assert "Please wait" in assert_plain(response, 429)
    assert 0 < int(response.headers["retry-after"]) <= 60
    assert "Retry-After" in response.headers["access-control-expose-headers"]


def test_register_limit(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_REGISTER", "1/60")
    assert register(client).status_code == 200
    assert_plain(register(client), 429)


def test_user_limits_follow_the_account(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ASK", "1/60")
    ask = guardrails.rate_limit("ask")
    first, second = bearer(register(client)), bearer(register(client))

    from starlette.requests import Request

    def call(headers, host="10.0.0.1"):
        raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
        request = Request({"type": "http", "headers": raw, "client": (host, 1)})
        try:
            client.portal.call(ask, request)
        except guardrails.HTTPException as exc:
            return exc.status_code
        return 200

    assert call(first) == 200
    assert call(second) == 200
    assert call(first, host="10.0.0.9") == 429
    forged = {"Authorization": "Bearer " + jwt.encode({"sub": "1"}, "changeme", algorithm="HS256")}
    assert call(forged) == 200      # counted by address, never as user 1
    assert call(forged) == 429


# ─── Feedback ─────────────────────────────────────────────
@pytest.fixture
def answered(client):
    """-> (headers of the owner, id of one of their answers)"""
    from db.database import AsyncSessionLocal, QueryLog

    user = register(client)

    async def insert():
        async with AsyncSessionLocal() as db:
            log = QueryLog(user_id=user.json()["user"]["id"], question="q", answer="a")
            db.add(log)
            await db.commit()
            return log.id
    return bearer(user), client.portal.call(insert)


def test_voting_again_replaces_the_vote(client, answered):
    headers, query_id = answered
    first = client.post("/feedback/", json={"query_id": query_id, "rating": 1}, headers=headers)
    again = client.post("/feedback/", json={"query_id": query_id, "rating": 0, "comment": " why? "}, headers=headers)
    assert first.status_code == again.status_code == 200
    assert first.json()["id"] == again.json()["id"]


@pytest.mark.parametrize("change, status", [
    ({"comment": "x" * 1001}, 422), ({"rating": 5}, 400), ({"query_id": 10**30}, 422), ({"query_id": 0}, 422),
])
def test_bad_feedback(client, answered, change, status):
    headers, query_id = answered
    assert_plain(client.post("/feedback/", json={"query_id": query_id, "rating": 1, **change}, headers=headers), status)


def test_long_comment_names_the_limit(client, answered):
    headers, query_id = answered
    reply = client.post("/feedback/", json={"query_id": query_id, "rating": 1, "comment": "x" * 1001}, headers=headers)
    assert reply.status_code == 422
    assert "The limit is 1000 characters" in reply.json()["detail"]


def test_feedback_on_someone_elses_answer(client, answered):
    _, query_id = answered
    stranger = bearer(register(client))
    assert_plain(client.post("/feedback/", json={"query_id": query_id, "rating": 1}, headers=stranger), 404)
