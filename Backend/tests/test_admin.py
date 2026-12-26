"""Website settings, administrator access and roles."""
import pytest

from conftest import PASSWORD, Account
from db.database import AsyncSessionLocal, SiteSettings, User, UserRole


@pytest.fixture
def database(client):
    def run(work):
        async def go():
            async with AsyncSessionLocal() as db:
                result = await work(db)
                await db.commit()
                return result
        return client.portal.call(go)
    return run


@pytest.fixture
def admin(client, database):
    account = Account(client, "Admin")

    async def promote(db):
        (await db.get(User, account.id)).role = UserRole.admin
    database(promote)
    yield account

    async def clean(db):
        row = await db.get(SiteSettings, 1)
        if row:
            await db.delete(row)
        (await db.get(User, account.id)).role = UserRole.student
    database(clean)
    client.get("/site")     # puts the limits back


ADMIN_ROUTES = [("GET", "/admin/settings"), ("PUT", "/admin/settings"), ("GET", "/admin/overview"),
                ("GET", "/admin/users"), ("PUT", "/admin/users/1/role")]


@pytest.mark.parametrize("method, path", ADMIN_ROUTES)
@pytest.mark.parametrize("role", ["student", "faculty"])
def test_only_administrators_get_in(client, make_account, method, path, role):
    assert client.request(method, path, json={"role": "admin"}).status_code == 401
    assert make_account(role=role).request(method, path, json={"role": "admin"}).status_code == 403


def test_every_admin_route_is_in_the_list_above(client):
    from main import app
    found = {(m, r.path.replace("{user_id}", "1")) for r in app.routes if r.path.startswith("/admin") for m in r.methods}
    assert found == set(ADMIN_ROUTES)


def test_a_demoted_administrator_is_locked_out_at_once(admin, database):
    assert admin.get("/admin/settings").status_code == 200

    async def demote(db):
        (await db.get(User, admin.id)).role = UserRole.student
    database(demote)
    assert admin.get("/admin/settings").status_code == 403


def test_visitors_see_only_public_settings(client, admin):
    admin.put("/admin/settings", json={"site_name": " Dar  ul Kutub ", "announcement": "Closed on Friday"})
    seen = client.get("/site").json()
    assert seen["site_name"] == "Dar ul Kutub" and seen["announcement"] == "Closed on Friday"
    assert not {"questions_per_minute", "default_strictness"} & set(seen)


def test_a_partial_change_keeps_the_rest(admin):
    admin.put("/admin/settings", json={"tagline": "Read more", "show_3d": False})
    saved = admin.put("/admin/settings", json={"default_theme": "light"}).json()
    assert (saved["tagline"], saved["show_3d"], saved["default_theme"]) == ("Read more", False, "light")
    assert admin.get("/admin/settings").json() == saved


@pytest.mark.parametrize("change, words", [
    ({"site_name": "  "}, "enter a name"), ({"site_name": "x" * 31}, "30 characters"),
    ({"announcement": "x" * 301}, "300 characters"), ({"max_upload_mb": 21}, "1 to 20"),
    ({"max_upload_mb": 0}, "1 to 20"), ({"questions_per_minute": 0}, "1 to 1000"),
    ({"uploads_per_hour": 1001}, "1 to 1000"), ({"max_upload_mb": None}, "not valid"),
    ({"default_theme": "pink"}, "not valid"), ({"uploads_enabled": "no"}, "not valid"),
    ({"site_name": "\ud800"}, "broken character"), ({"jwt_secret": "x"}, "does not exist"),
])
def test_wrong_values_are_explained_and_not_saved(admin, change, words):
    import json
    before = admin.get("/admin/settings").json()
    response = admin.put("/admin/settings", content=json.dumps(change))
    assert response.status_code == 422 and words in response.json()["detail"]
    assert admin.get("/admin/settings").json() == before


def test_sign_ups_can_be_turned_off(client, admin):
    admin.put("/admin/settings", json={"allow_registration": False})
    body = {"email": "late@example.com", "name": "Late", "password": PASSWORD}
    response = client.post("/auth/register", json=body)
    assert response.status_code == 403 and "turned off" in response.json()["detail"]
    login = client.post("/auth/login", data={"username": admin.email, "password": PASSWORD})
    assert login.status_code == 200 and login.json()["user"]["role"] == "admin"


def test_uploads_and_questions_can_be_turned_off(admin, alice, make_pdf):
    admin.put("/admin/settings", json={"uploads_enabled": False, "asking_enabled": False})
    assert alice.upload(make_pdf(["Bees dance."])).status_code == 403
    assert alice.ask("Do bees dance?").status_code == 403
    admin.put("/admin/settings", json={"uploads_enabled": True, "asking_enabled": True})
    assert alice.upload(make_pdf(["Bees dance to tell others where flowers are."])).status_code == 200
    assert alice.ask("Do bees dance?").status_code == 200


def test_the_largest_book_size_is_enforced(admin, alice, make_pdf):
    admin.put("/admin/settings", json={"max_upload_mb": 1})
    response = alice.upload(make_pdf(["Bees."]) + b"\n" * (1024 * 1024))
    assert response.status_code == 413 and "1 MB" in response.json()["detail"]


def test_the_question_limit_is_enforced_and_can_be_lifted(admin, alice, reset_rate_limits):
    admin.put("/admin/settings", json={"questions_per_minute": 2})
    assert [alice.ask("Hello?").status_code for _ in range(3)] == [200, 200, 429]
    admin.put("/admin/settings", json={"questions_per_minute": None})
    assert alice.ask("Hello?").status_code == 200


def test_default_answers_apply_until_a_reader_chooses(admin, alice):
    alice.put("/settings/research", json={"strictness": "relaxed"})
    admin.put("/admin/settings", json={"default_strictness": "strict", "default_answer_length": "short"})
    assert alice.get("/settings/research").json()["strictness"] == "relaxed"
    fresh = Account(admin.client, "Fresh").get("/settings/research").json()
    assert (fresh["strictness"], fresh["answer_length"]) == ("strict", "short")


def test_a_damaged_saved_value_falls_back_alone(client, admin, database):
    async def damage(db):
        await db.merge(SiteSettings(id=1, data='{"site_name": "Kept", "max_upload_mb": 999, "gone": 1}'))
    database(damage)
    seen = client.get("/site").json()
    assert (seen["site_name"], seen["max_upload_mb"]) == ("Kept", 20)


def test_overview_counts_and_never_shows_keys(admin, monkeypatch):
    monkeypatch.setenv("PINECONE_API_KEY", "secret-value")
    response = admin.get("/admin/overview")
    assert response.json()["users"] >= 1 and "secret-value" not in response.text
    assert response.json()["server_limits"]["questions_per_minute"] == "20 every 1 minute"


def test_users_can_be_found_without_password_hashes(admin, alice):
    found = admin.get("/admin/users", params={"search": alice.email.upper()}).json()
    assert found["total"] == 1 and set(found["users"][0]) == {"id", "name", "email", "role", "books", "questions"}
    assert admin.get("/admin/users", params={"search": "%"}).json()["total"] == 0


def test_roles_can_be_changed_but_one_administrator_stays(admin, alice):
    only = admin.put(f"/admin/users/{admin.id}/role", json={"role": "student"})
    assert only.status_code == 400 and "only administrator" in only.json()["detail"]
    assert admin.put(f"/admin/users/{alice.id}/role", json={"role": "admin"}).status_code == 200
    assert alice.get("/admin/overview").status_code == 200
    assert admin.put(f"/admin/users/{alice.id}/role", json={"role": "student"}).status_code == 200
    assert alice.get("/admin/overview").status_code == 403
    assert admin.put("/admin/users/999999/role", json={"role": "faculty"}).status_code == 404
    assert admin.put(f"/admin/users/{alice.id}/role", json={"role": "king"}).status_code == 422


def test_the_command_makes_an_administrator(client, alice, database):
    from make_admin import make_admin
    assert client.portal.call(make_admin, alice.email.upper()) == alice.email
    assert alice.get("/admin/overview").status_code == 200

    async def undo(db):
        (await db.get(User, alice.id)).role = UserRole.student
    database(undo)
    with pytest.raises(LookupError, match="No account"):
        client.portal.call(make_admin, "nobody@example.com")
