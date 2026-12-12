import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from backend.auth import hash_password
from backend.database import SessionLocal
from backend.main import app
from backend.models import Bookmark, Role, SearchHistory, User
from backend.routers import users as users_router

client = TestClient(app)
PASSWORD = "secret-pass-1"


def _email() -> str:
    return f"test-{uuid.uuid4().hex[:10]}@example.com"


def _login(email: str, password: str = PASSWORD):
    return client.post("/auth/login", data={"username": email, "password": password})


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def created():
    emails: list[str] = []
    yield emails
    with SessionLocal() as db:
        db.execute(delete(User).where(User.email.in_(emails)))
        db.commit()


def _register(created, name="Test User") -> str:
    email = _email()
    created.append(email)
    r = client.post("/auth/register", json={"name": name, "email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return email


def _make_admin(created) -> str:
    email = _email()
    created.append(email)
    with SessionLocal() as db:
        db.add(User(name="Adm", email=email, password_hash=hash_password(PASSWORD), role=Role.admin))
        db.commit()
    return email


def test_register_defaults_to_student_and_hides_hash(created):
    email = _email()
    created.append(email)
    r = client.post("/auth/register", json={"name": "A", "email": email, "password": PASSWORD, "role": "admin"})
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "student"  # role in payload is ignored
    assert "password_hash" not in body and "password" not in body


def test_duplicate_email_rejected_case_insensitive(created):
    email = _register(created)
    r = client.post("/auth/register", json={"name": "B", "email": email.upper(), "password": PASSWORD})
    assert r.status_code == 409


def test_short_password_rejected():
    r = client.post("/auth/register", json={"name": "A", "email": _email(), "password": "short"})
    assert r.status_code == 422


def test_login_and_me(created):
    email = _register(created)
    r = _login(email)
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/auth/me", headers=_headers(token))
    assert me.status_code == 200 and me.json()["email"] == email


def test_wrong_password_and_unknown_user(created):
    email = _register(created)
    assert _login(email, "wrong-password").status_code == 401
    assert _login(_email()).status_code == 401


def test_protected_endpoint_needs_valid_token():
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=_headers("garbage")).status_code == 401


def test_student_cannot_list_users(created):
    token = _login(_register(created)).json()["access_token"]
    assert client.get("/users", headers=_headers(token)).status_code == 403


def test_admin_can_manage_roles(created):
    admin_token = _login(_make_admin(created)).json()["access_token"]
    student_email = _register(created)
    student_token = _login(student_email).json()["access_token"]
    student_id = client.get("/auth/me", headers=_headers(student_token)).json()["id"]

    users = client.get("/users", headers=_headers(admin_token))
    assert users.status_code == 200 and any(u["id"] == student_id for u in users.json())

    r = client.patch(f"/users/{student_id}/role", json={"role": "librarian"}, headers=_headers(admin_token))
    assert r.status_code == 200 and r.json()["role"] == "librarian"
    # role change applies to the existing token immediately
    assert client.get("/auth/me", headers=_headers(student_token)).json()["role"] == "librarian"

    assert client.delete(f"/users/{student_id}", headers=_headers(admin_token)).status_code == 204
    assert client.get("/auth/me", headers=_headers(student_token)).status_code == 401


def _me(token) -> dict:
    return client.get("/auth/me", headers=_headers(token)).json()


def test_admin_can_step_down_when_another_admin_exists(created):
    old = _login(_make_admin(created)).json()["access_token"]
    new = _login(_make_admin(created)).json()["access_token"]
    r = client.patch(f"/users/{_me(old)['id']}/role", json={"role": "librarian"}, headers=_headers(old))
    assert r.status_code == 200 and r.json()["role"] == "librarian"
    assert client.get("/users", headers=_headers(old)).status_code == 403   # admin rights end immediately
    assert client.get("/users", headers=_headers(new)).status_code == 200   # the other admin is unaffected


def test_admin_can_delete_own_account_when_another_admin_exists(created):
    old = _login(_make_admin(created)).json()["access_token"]
    _login(_make_admin(created))
    assert client.delete(f"/users/{_me(old)['id']}", headers=_headers(old)).status_code == 204
    assert client.get("/auth/me", headers=_headers(old)).status_code == 401  # the deleted account is logged out


def test_handing_over_admin_to_a_new_person(created):
    """Old admin promotes a registered student; the new admin then removes the old admin's rights."""
    old = _login(_make_admin(created)).json()["access_token"]
    student_email = _register(created)
    student = _login(student_email).json()["access_token"]
    student_id = _me(student)["id"]
    r = client.patch(f"/users/{student_id}/role", json={"role": "admin"}, headers=_headers(old))
    assert r.status_code == 200 and r.json()["role"] == "admin"
    assert client.get("/users", headers=_headers(student)).status_code == 200   # now an admin, same token
    r = client.patch(f"/users/{_me(old)['id']}/role", json={"role": "student"}, headers=_headers(student))
    assert r.status_code == 200 and client.get("/users", headers=_headers(old)).status_code == 403


def test_the_only_admin_cannot_be_demoted_or_deleted(created, monkeypatch):
    token = _login(_make_admin(created)).json()["access_token"]
    my_id = _me(token)["id"]
    # The shared test database also holds the real admin, so simulate "only one admin exists".
    monkeypatch.setattr(users_router, "_admins_locked", lambda db: [object()])
    r = client.patch(f"/users/{my_id}/role", json={"role": "student"}, headers=_headers(token))
    assert r.status_code == 400 and "only admin" in r.json()["detail"]
    assert client.delete(f"/users/{my_id}", headers=_headers(token)).status_code == 400
    assert client.get("/users", headers=_headers(token)).status_code == 200    # still an admin
    # the protection concerns admins only: changing a student's role is still fine
    student_id = _me(_login(_register(created)).json()["access_token"])["id"]
    r = client.patch(f"/users/{student_id}/role", json={"role": "librarian"}, headers=_headers(token))
    assert r.status_code == 200


def test_deleting_a_student_also_removes_their_bookmarks_and_history(created):
    admin = _headers(_login(_make_admin(created)).json()["access_token"])
    student = _headers(_login(_register(created)).json()["access_token"])
    student_id = client.get("/auth/me", headers=student).json()["id"]
    res = client.post("/resources", headers=admin, json={
        "title": f"ZZTEST cascade {uuid.uuid4().hex[:6]}", "type": "book", "abstract": "temporary", "year": 2001}).json()
    try:
        assert client.put(f"/bookmarks/{res['id']}", headers=student).status_code == 204
        assert client.get("/search", params={"q": "zztest cascade"}, headers=student).status_code == 200
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(Bookmark).where(Bookmark.user_id == student_id)) == 1
            assert db.scalar(select(func.count()).select_from(SearchHistory).where(SearchHistory.user_id == student_id)) == 1
        assert client.delete(f"/users/{student_id}", headers=admin).status_code == 204
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(Bookmark).where(Bookmark.user_id == student_id)) == 0
            assert db.scalar(select(func.count()).select_from(SearchHistory).where(SearchHistory.user_id == student_id)) == 0
    finally:
        client.delete(f"/resources/{res['id']}", headers=admin)
