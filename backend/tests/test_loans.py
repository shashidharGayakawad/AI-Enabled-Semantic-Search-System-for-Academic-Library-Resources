import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.auth import hash_password
from backend.database import SessionLocal
from backend.main import app
from backend.models import Resource, ResourceType, Role, User

client = TestClient(app)
PASSWORD = "secret-pass-1"
TAG = "ZZLOAN"


def _user(role: Role) -> dict:
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name=f"U-{role.value}", email=email, password_hash=hash_password(PASSWORD), role=role))
        db.commit()
    token = client.post("/auth/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _resource(copies: int) -> int:
    with SessionLocal() as db:
        r = Resource(title=f"{TAG} {uuid.uuid4().hex[:6]}", authors=["A"], type=ResourceType.book, total_copies=copies)
        db.add(r)
        db.commit()
        return r.id


@pytest.fixture(autouse=True)
def cleanup():
    yield
    with SessionLocal() as db:
        db.execute(delete(Resource).where(Resource.title.like(f"{TAG}%")))
        db.execute(delete(User).where(User.email.like("test-%@example.com")))
        db.commit()


@pytest.fixture
def staff():
    return _user(Role.librarian)


def _avail(rid, headers):
    r = client.get(f"/resources/{rid}", headers=headers).json()
    return r["available_copies"], r["total_copies"]


def test_full_lifecycle_counts_notifications_and_due_date(staff):
    rid = _resource(copies=1)
    alice, bob = _user(Role.student), _user(Role.student)

    a = client.post("/loans", json={"resource_id": rid}, headers=alice)
    b = client.post("/loans", json={"resource_id": rid}, headers=bob)
    assert a.status_code == b.status_code == 201
    assert a.json()["queue_position"] == 1 and b.json()["queue_position"] == 2
    assert client.post("/loans", json={"resource_id": rid}, headers=alice).status_code == 409  # one open request
    assert _avail(rid, alice) == (1, 1)

    queue = client.get("/loans", params={"view": "pending", "resource_id": rid}, headers=staff).json()
    assert [l["id"] for l in queue] == [a.json()["id"], b.json()["id"]]

    # The librarian picks the second person; that reserves the only copy.
    r = client.post(f"/loans/{b.json()['id']}/assign", headers=staff)
    assert r.status_code == 200 and r.json()["status"] == "ready"
    assert _avail(rid, alice) == (0, 1)
    assert client.post(f"/loans/{a.json()['id']}/assign", headers=staff).status_code == 409  # none left
    assert client.get(f"/resources/{rid}", headers=alice).json()["my_loan"]["queue_position"] == 1

    notes = client.get("/notifications", headers=bob).json()
    assert notes["unread"] == 1 and "collect" in notes["items"][0]["message"].lower()

    r = client.post(f"/loans/{b.json()['id']}/collect", headers=staff).json()
    assert r["status"] == "borrowed"
    due = datetime.fromisoformat(r["due_at"])
    assert abs(due - (datetime.now(timezone.utc) + timedelta(days=15))) < timedelta(minutes=1)
    assert _avail(rid, alice) == (0, 1)

    assert client.post(f"/loans/{b.json()['id']}/return", headers=staff).json()["status"] == "returned"
    assert _avail(rid, alice) == (1, 1)
    assert client.post(f"/loans/{a.json()['id']}/assign", headers=staff).status_code == 200


def test_students_cannot_use_the_desk_and_cannot_touch_others_requests(staff):
    rid = _resource(copies=2)
    alice, bob = _user(Role.student), _user(Role.student)
    loan = client.post("/loans", json={"resource_id": rid}, headers=alice).json()
    assert client.get("/loans", headers=bob).status_code == 403
    assert client.post(f"/loans/{loan['id']}/assign", headers=bob).status_code == 403
    assert client.post(f"/loans/{loan['id']}/cancel", headers=bob).status_code == 404
    assert client.post(f"/loans/{loan['id']}/cancel", headers=alice).json()["status"] == "cancelled"
    # After cancelling, a new request is allowed.
    assert client.post("/loans", json={"resource_id": rid}, headers=alice).status_code == 201


def test_reject_notifies_with_reason_and_cancelling_a_reservation_frees_the_copy(staff):
    rid = _resource(copies=1)
    alice, bob = _user(Role.student), _user(Role.student)
    la = client.post("/loans", json={"resource_id": rid}, headers=alice).json()
    lb = client.post("/loans", json={"resource_id": rid}, headers=bob).json()

    r = client.post(f"/loans/{la['id']}/reject", json={"note": "Reference copy only"}, headers=staff).json()
    assert r["status"] == "rejected"
    assert "Reference copy only" in client.get("/notifications", headers=alice).json()["items"][0]["message"]

    client.post(f"/loans/{lb['id']}/assign", headers=staff)
    assert _avail(rid, bob) == (0, 1)
    assert client.post(f"/loans/{lb['id']}/cancel", headers=staff).json()["status"] == "cancelled"
    assert _avail(rid, bob) == (1, 1)


def test_copies_cannot_drop_below_those_out_and_digital_only_cannot_be_requested(staff):
    rid = _resource(copies=2)
    alice = _user(Role.student)
    loan = client.post("/loans", json={"resource_id": rid}, headers=alice).json()
    client.post(f"/loans/{loan['id']}/assign", headers=staff)
    assert client.patch(f"/resources/{rid}", json={"total_copies": 0}, headers=staff).status_code == 409
    assert client.patch(f"/resources/{rid}", json={"total_copies": 1}, headers=staff).status_code == 200

    digital = _resource(copies=0)
    assert client.post("/loans", json={"resource_id": digital}, headers=alice).status_code == 409


def test_search_results_carry_copy_counts(staff):
    rid = _resource(copies=4)
    hits = client.get("/search", params={"q": TAG, "mode": "keyword"}, headers=staff).json()["results"]
    hit = next(h for h in hits if h["id"] == rid)
    assert hit["total_copies"] == 4 and hit["available_copies"] == 4


def test_notifications_mark_read(staff):
    rid = _resource(copies=1)
    alice = _user(Role.student)
    loan = client.post("/loans", json={"resource_id": rid}, headers=alice).json()
    client.post(f"/loans/{loan['id']}/assign", headers=staff)
    client.post(f"/loans/{loan['id']}/collect", headers=staff)
    data = client.get("/notifications", headers=alice).json()
    assert data["unread"] == 2
    assert client.post(f"/notifications/{data['items'][0]['id']}/read", headers=alice).status_code == 204
    assert client.get("/notifications", headers=alice).json()["unread"] == 1
    assert client.post(f"/notifications/{data['items'][0]['id']}/read", headers=staff).status_code == 404
    client.post("/notifications/read-all", headers=alice)
    assert client.get("/notifications", headers=alice).json()["unread"] == 0
