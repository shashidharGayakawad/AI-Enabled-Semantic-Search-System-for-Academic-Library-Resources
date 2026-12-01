import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend.auth import hash_password
from backend.database import SessionLocal
from backend.main import app
from backend.models import Resource, Role, User
from backend.scripts import seed_data

client = TestClient(app)
PASSWORD = "secret-pass-1"


@pytest.fixture(scope="module", autouse=True)
def seeded():
    seed_data.main()


def _make_user():
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name="S", email=email, password_hash=hash_password(PASSWORD), role=Role.student))
        db.commit()
    token = client.post("/auth/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def me():
    h = _make_user()
    yield h
    with SessionLocal() as db:
        db.execute(delete(User).where(User.email.like("test-%@example.com")))
        db.commit()


def rid(title: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(Resource.id).where(Resource.title == title))


DEEP = "Deep Neural Networks for Image Recognition"
ML = "Introduction to Machine Learning Foundations"
PHOTO = "Photosynthesis and Plant Energy Metabolism"


# ---- detail ---------------------------------------------------------------

def test_detail_includes_chunk_count_and_bookmark_state(me):
    r = client.get(f"/resources/{rid(PHOTO)}", headers=me).json()
    assert r["title"] == PHOTO and r["chunk_count"] >= 4 and r["has_file"] is True
    assert r["is_bookmarked"] is False
    client.put(f"/bookmarks/{r['id']}", headers=me)
    assert client.get(f"/resources/{r['id']}", headers=me).json()["is_bookmarked"] is True


def test_bookmark_state_is_per_user(me):
    other = _make_user()
    client.put(f"/bookmarks/{rid(ML)}", headers=me)
    assert client.get(f"/resources/{rid(ML)}", headers=other).json()["is_bookmarked"] is False


# ---- similar --------------------------------------------------------------

def test_similar_resources(me):
    r = client.get(f"/resources/{rid(DEEP)}/similar", params={"limit": 5}, headers=me)
    assert r.status_code == 200
    hits = r.json()
    assert 1 <= len(hits) <= 5
    assert DEEP not in [h["title"] for h in hits]  # never recommends itself
    scores = [h["score"] for h in hits]
    assert scores == sorted(scores, reverse=True) and all(0.3 <= s <= 1 for s in scores)
    assert ML in [h["title"] for h in hits]


def test_similar_unrelated_topic_stays_on_topic(me):
    hits = client.get(f"/resources/{rid(PHOTO)}/similar", headers=me).json()
    assert all(h["subject"] != "Computer Science" for h in hits)


def test_similar_edge_cases(me):
    assert client.get("/resources/99999999/similar", headers=me).status_code == 404
    assert client.get(f"/resources/{rid(DEEP)}/similar", params={"limit": 500}, headers=me).status_code == 200
    assert client.get(f"/resources/{rid(DEEP)}/similar").status_code == 401


# ---- bookmarks ------------------------------------------------------------

def test_bookmark_lifecycle_is_idempotent(me):
    a, b = rid(ML), rid(DEEP)
    assert client.get("/bookmarks", headers=me).json() == {"total": 0, "items": []}
    assert client.put(f"/bookmarks/{a}", headers=me).status_code == 204
    assert client.put(f"/bookmarks/{a}", headers=me).status_code == 204  # repeat is a no-op
    assert client.put(f"/bookmarks/{b}", headers=me).status_code == 204

    body = client.get("/bookmarks", headers=me).json()
    assert body["total"] == 2
    assert [i["title"] for i in body["items"]] == [DEEP, ML]  # most recently saved first
    assert "bookmarked_at" in body["items"][0] and "embedding" not in body["items"][0]

    assert client.delete(f"/bookmarks/{a}", headers=me).status_code == 204
    assert client.delete(f"/bookmarks/{a}", headers=me).status_code == 204  # repeat is a no-op
    assert [i["title"] for i in client.get("/bookmarks", headers=me).json()["items"]] == [DEEP]


def test_bookmarks_are_private_and_validated(me):
    other = _make_user()
    client.put(f"/bookmarks/{rid(ML)}", headers=me)
    assert client.get("/bookmarks", headers=other).json()["total"] == 0
    assert client.put("/bookmarks/99999999", headers=me).status_code == 404
    assert client.get("/bookmarks").status_code == 401


def test_deleting_a_resource_removes_its_bookmarks(me):
    staff = _make_user_with_role(Role.librarian)
    res = client.post("/resources", headers=staff, json={
        "title": f"ZZTEST Temp {uuid.uuid4().hex[:6]}", "type": "book", "abstract": "temporary", "year": 2001}).json()
    client.put(f"/bookmarks/{res['id']}", headers=me)
    assert client.get("/bookmarks", headers=me).json()["total"] == 1
    assert client.delete(f"/resources/{res['id']}", headers=staff).status_code == 204
    assert client.get("/bookmarks", headers=me).json()["total"] == 0


def _make_user_with_role(role):
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name="L", email=email, password_hash=hash_password(PASSWORD), role=role))
        db.commit()
    token = client.post("/auth/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---- search history -------------------------------------------------------

def test_searches_are_recorded_newest_first_without_duplicates(me):
    for q in ("machine learning", "earthquake", "Machine Learning", "machine learning"):
        client.get("/search", params={"q": q}, headers=me)
    hist = client.get("/history", headers=me).json()
    assert [h["query"] for h in hist] == ["machine learning", "earthquake"]
    assert set(hist[0]) == {"id", "query", "created_at"}


def test_blank_filter_only_and_paging_are_not_recorded(me):
    client.get("/search", params={"subject": "Civil Engineering"}, headers=me)      # browse only
    client.get("/search", params={"q": "thermodynamics", "page": 2}, headers=me)    # paging
    client.get("/search", params={"q": "   ", "subject": "Biology"}, headers=me)    # blank query
    assert client.get("/history", headers=me).json() == []
    client.get("/search", params={"q": "thermodynamics", "page": 1}, headers=me)
    assert [h["query"] for h in client.get("/history", headers=me).json()] == ["thermodynamics"]


def test_history_is_private_and_deletable(me):
    other = _make_user()
    client.get("/search", params={"q": "robotics"}, headers=me)
    client.get("/search", params={"q": "poetry"}, headers=me)
    client.get("/search", params={"q": "robotics"}, headers=me)
    assert client.get("/history", headers=other).json() == []

    entries = client.get("/history", headers=me).json()
    assert [e["query"] for e in entries] == ["robotics", "poetry"]
    # a user cannot delete someone else's entry
    assert client.delete(f"/history/{entries[0]['id']}", headers=other).status_code == 404
    assert client.delete(f"/history/{entries[0]['id']}", headers=me).status_code == 204
    assert [e["query"] for e in client.get("/history", headers=me).json()] == ["poetry"]
    assert client.delete("/history", headers=me).status_code == 204
    assert client.get("/history", headers=me).json() == []
    assert client.get("/history").status_code == 401


def test_history_limit(me):
    for q in ("alpha topic", "beta topic", "gamma topic"):
        client.get("/search", params={"q": q}, headers=me)
    assert len(client.get("/history", params={"limit": 2}, headers=me).json()) == 2


def test_search_results_report_bookmark_state(me):
    ml = rid(ML)
    first = client.get("/search", params={"q": "machine learning foundations"}, headers=me).json()["results"]
    assert first and all(h["is_bookmarked"] is False for h in first)
    client.put(f"/bookmarks/{ml}", headers=me)
    after = {h["id"]: h["is_bookmarked"] for h in
             client.get("/search", params={"q": "machine learning foundations"}, headers=me).json()["results"]}
    assert after[ml] is True and sum(after.values()) == 1
    other = _make_user()  # bookmark state is per user
    assert not any(h["is_bookmarked"] for h in
                   client.get("/search", params={"q": "machine learning foundations"}, headers=other).json()["results"])
