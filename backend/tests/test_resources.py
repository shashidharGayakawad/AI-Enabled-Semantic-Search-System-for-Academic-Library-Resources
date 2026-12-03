import uuid

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend import config
from backend.auth import hash_password
from backend.database import SessionLocal
from backend.main import app
from backend.models import Chunk, Resource, Role, User
from backend.services.ingestion import chunk_text, clean_text

client = TestClient(app)
PASSWORD = "secret-pass-1"
TAG = "ZZTEST"


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _user(role: Role) -> str:
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name="T", email=email, password_hash=hash_password(PASSWORD), role=role))
        db.commit()
    r = client.post("/auth/login", data={"username": email, "password": PASSWORD})
    return r.json()["access_token"]


@pytest.fixture(autouse=True)
def cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_DIR", str(tmp_path))
    yield
    with SessionLocal() as db:
        db.execute(delete(Resource).where(Resource.title.like(f"{TAG}%")))
        db.execute(delete(User).where(User.email.like("test-%@example.com")))
        db.commit()


@pytest.fixture
def staff():
    return _headers(_user(Role.librarian))


@pytest.fixture
def student():
    return _headers(_user(Role.student))


def _payload(**kw):
    base = {
        "title": f"{TAG} Intro to {uuid.uuid4().hex[:6]}",
        "authors": ["A. Author", "B. Writer"],
        "abstract": "A study of neural networks for image recognition.",
        "year": 2020, "subject": "Computer Science", "type": "paper",
        "identifier": f"10.1000/{uuid.uuid4().hex[:8]}", "department": "CS",
    }
    base.update(kw)
    return base


def _pdf(path, text):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=10)
    doc.save(path)
    doc.close()


# ---- pure text processing -------------------------------------------------

def test_clean_text_joins_hyphenation_and_lines():
    out = clean_text("compu-\ntation is   fun\nand useful.\n\nNew para.")
    assert out == "computation is fun and useful.\n\nNew para."


def test_chunk_text_overlap_and_coverage():
    words = [f"w{i}" for i in range(450)]
    chunks = chunk_text(" ".join(words), size=200, overlap=40)
    assert len(chunks) == 3
    assert chunks[0].split()[-40:] == chunks[1].split()[:40]
    assert chunks[-1].split()[-1] == "w449"
    assert chunk_text("") == [] and chunk_text("short text") == ["short text"]


# ---- API ------------------------------------------------------------------

def test_create_requires_staff(student):
    assert client.post("/resources", json=_payload()).status_code == 401
    assert client.post("/resources", json=_payload(), headers=student).status_code == 403


def test_create_get_list_update_delete(staff, student):
    r = client.post("/resources", json=_payload(), headers=staff)
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["has_file"] is False and "embedding" not in res

    assert client.get(f"/resources/{res['id']}", headers=student).json()["title"] == res["title"]
    assert client.get("/resources", headers=student).json()["total"] >= 1

    r = client.patch(f"/resources/{res['id']}", json={"year": 2021}, headers=staff)
    assert r.status_code == 200 and r.json()["year"] == 2021
    assert client.patch(f"/resources/{res['id']}", json={"year": 2022}, headers=student).status_code == 403

    assert client.delete(f"/resources/{res['id']}", headers=staff).status_code == 204
    assert client.get(f"/resources/{res['id']}", headers=staff).status_code == 404


def test_duplicate_identifier_and_title_rejected(staff):
    p = _payload()
    assert client.post("/resources", json=p, headers=staff).status_code == 201
    same_id = _payload(identifier=p["identifier"].upper())
    assert client.post("/resources", json=same_id, headers=staff).status_code == 409
    same_title = _payload(title=p["title"].lower() + "!", identifier=None)
    assert client.post("/resources", json=same_title, headers=staff).status_code == 409
    other_year = _payload(title=p["title"], year=1999, identifier=None)
    assert client.post("/resources", json=other_year, headers=staff).status_code == 201


def test_update_cannot_collide_with_other_resource(staff):
    a = client.post("/resources", json=_payload(), headers=staff).json()
    b = client.post("/resources", json=_payload(), headers=staff).json()
    r = client.patch(f"/resources/{b['id']}", json={"identifier": a["identifier"]}, headers=staff)
    assert r.status_code == 409
    # keeping its own identifier is fine
    assert client.patch(f"/resources/{a['id']}", json={"identifier": a["identifier"]}, headers=staff).status_code == 200


def test_validation(staff):
    assert client.post("/resources", json=_payload(type="magazine"), headers=staff).status_code == 422
    assert client.post("/resources", json=_payload(year=12), headers=staff).status_code == 422


def test_editing_abstract_regenerates_embedding(staff):
    res = client.post("/resources", json=_payload(), headers=staff).json()
    with SessionLocal() as db:
        before = list(db.get(Resource, res["id"]).abstract_embedding)
    client.patch(f"/resources/{res['id']}", json={"year": 2023}, headers=staff)
    with SessionLocal() as db:
        assert list(db.get(Resource, res["id"]).abstract_embedding) == before  # unchanged text -> unchanged vector
    client.patch(f"/resources/{res['id']}", json={"abstract": "Medieval castle architecture in Europe."}, headers=staff)
    with SessionLocal() as db:
        after = list(db.get(Resource, res["id"]).abstract_embedding)
    assert after != before


def test_pdf_upload_chunks_and_replace(staff, student, tmp_path):
    res = client.post("/resources", json=_payload(), headers=staff).json()
    pdf = tmp_path / "paper.pdf"
    _pdf(str(pdf), ("Gradient descent optimizes neural network weights. " * 60))
    with pdf.open("rb") as f:
        r = client.post(f"/resources/{res['id']}/file", files={"file": ("paper.pdf", f, "application/pdf")}, headers=staff)
    assert r.status_code == 200 and r.json()["has_file"] is True
    with SessionLocal() as db:
        chunks = db.scalars(select(Chunk).where(Chunk.resource_id == res["id"])).all()
        assert len(chunks) >= 2
        assert len(chunks[0].embedding) == 384
        old_path = db.get(Resource, res["id"]).file_path

    dl = client.get(f"/resources/{res['id']}/file", headers=student)
    assert dl.status_code == 200 and dl.content.startswith(b"%PDF")

    # re-upload replaces chunks and removes the old file
    txt = ("Medieval castles were built for defence. " * 30).encode()
    r = client.post(f"/resources/{res['id']}/file", files={"file": ("n.txt", txt, "text/plain")}, headers=staff)
    assert r.status_code == 200
    with SessionLocal() as db:
        chunks = db.scalars(select(Chunk).where(Chunk.resource_id == res["id"])).all()
        assert chunks and all("Medieval" in c.text or "castles" in c.text for c in chunks)
    from backend import storage
    assert "/" not in old_path and "\\" not in old_path  # only the file name is stored
    assert not storage.resolve(old_path).exists()  # the replaced file was deleted

    # deleting the resource removes chunks and file
    assert client.delete(f"/resources/{res['id']}", headers=staff).status_code == 204
    with SessionLocal() as db:
        assert db.scalars(select(Chunk).where(Chunk.resource_id == res["id"])).first() is None


def test_bad_uploads_rejected(staff, tmp_path):
    res = client.post("/resources", json=_payload(), headers=staff).json()
    url = f"/resources/{res['id']}/file"
    assert client.post(url, files={"file": ("a.exe", b"x", "application/octet-stream")}, headers=staff).status_code == 415
    assert client.post(url, files={"file": ("a.pdf", b"not a pdf", "application/pdf")}, headers=staff).status_code == 422
    assert client.post(url, files={"file": ("a.txt", b"   \n ", "text/plain")}, headers=staff).status_code == 422
    assert client.get(url, headers=staff).status_code == 404  # nothing was attached
    assert list(tmp_path.glob("*")) == []  # rejected files are not left on disk
