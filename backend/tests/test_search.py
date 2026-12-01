import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.auth import hash_password
from backend.database import SessionLocal
from backend.main import app
from backend.models import Role, User
from backend.scripts import seed_data

client = TestClient(app)
PASSWORD = "secret-pass-1"


@pytest.fixture(scope="module", autouse=True)
def seeded():
    seed_data.main()  # idempotent: loads the demo library if it is missing


@pytest.fixture(scope="module")
def headers():
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name="S", email=email, password_hash=hash_password(PASSWORD), role=Role.student))
        db.commit()
    token = client.post("/auth/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
    yield {"Authorization": f"Bearer {token}"}
    with SessionLocal() as db:
        db.execute(delete(User).where(User.email == email))
        db.commit()


def run(headers, **params):
    r = client.get("/search", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def titles(body):
    return [h["title"] for h in body["results"]]


def test_requires_login():
    assert client.get("/search", params={"q": "x"}).status_code == 401


def test_semantic_finds_paraphrase_with_no_shared_words(headers):
    body = run(headers, q="how do computers recognize pictures", mode="semantic")
    assert body["results"][0]["title"] == "Deep Neural Networks for Image Recognition"
    assert body["results"][0]["matched_by"] == ["semantic"]
    # keyword search cannot do this: no result shares a word
    assert run(headers, q="how do computers recognize pictures", mode="keyword")["total"] == 0


@pytest.mark.parametrize("query,expected", [
    ("teaching machines to learn from data", "Introduction to Machine Learning Foundations"),
    ("storing electricity for when the sun is not shining", "Grid Scale Energy Storage: Technologies and Economics"),
    ("how plants make sugar from light", "Photosynthesis and Plant Energy Metabolism"),
    ("ways to reduce anxiety in teenagers", "Social Media and Adolescent Mental Health"),
    ("building bridges that survive earthquakes", "Earthquake Resistant Design of Buildings"),
])
def test_hybrid_top_result(headers, query, expected):
    assert run(headers, q=query)["results"][0]["title"] == expected


def test_keyword_author_and_identifier(headers):
    body = run(headers, q="Priya Raman", mode="keyword")
    assert titles(body) == ["Introduction to Machine Learning Foundations"]
    for ident in ("SAMPLE-0001", "sample 0001", "sample0001"):
        top = run(headers, q=ident, mode="hybrid")["results"][0]
        assert top["title"] == "Introduction to Machine Learning Foundations" and top["matched_by"] == ["keyword"]
    assert run(headers, q="SAMPLE-0001", mode="keyword")["results"][0]["score"] == 1.0


def test_hybrid_combines_both_signals(headers):
    top = run(headers, q="earthquake")["results"][0]
    assert top["title"] == "Earthquake Resistant Design of Buildings"
    assert set(top["matched_by"]) == {"semantic", "keyword"} and top["score"] == 1.0


def test_chunk_level_retrieval_and_snippet(headers):
    # The detail is only in the full text of the uploaded document, not in its abstract.
    body = run(headers, q="what does rubisco do in the Calvin cycle", mode="semantic")
    top = body["results"][0]
    assert top["title"] == "Photosynthesis and Plant Energy Metabolism"
    assert "rubisco" in top["snippet"].lower() and len(top["snippet"]) <= 320
    body = run(headers, q="how does reciprocal rank fusion combine keyword and semantic rankings", mode="semantic")
    assert body["results"][0]["title"] == "Semantic Search for University Library Collections"
    assert "fusion" in body["results"][0]["snippet"].lower()
    # a terse keyword-style query still surfaces the thesis, next to the related IR textbook
    terse = run(headers, q="reciprocal rank fusion", mode="semantic")
    assert "Semantic Search for University Library Collections" in titles(terse)[:2]


def test_unrelated_query_gives_no_results_message(headers):
    for q in ("xyzzy qwerty plugh", "best pizza recipe in italy"):
        body = run(headers, q=q)
        assert body["total"] == 0 and body["results"] == []
        assert "No results" in body["message"]


def test_empty_query(headers):
    r = client.get("/search", params={"q": "   "}, headers=headers)
    assert r.status_code == 422 and "Enter a search query" in r.json()["detail"]


def test_filters(headers):
    body = run(headers, q="learning", type="thesis")
    assert body["total"] >= 1 and {h["type"] for h in body["results"]} == {"thesis"}

    body = run(headers, q="systems", year_min=2020, year_max=2022, page_size=50)
    assert body["total"] > 0 and all(2020 <= h["year"] <= 2022 for h in body["results"])

    body = run(headers, q="learning", subject="machine learning", department="computer science")
    assert body["total"] >= 1 and all(h["subject"] == "Machine Learning" for h in body["results"])

    body = run(headers, q="learning", author="okafor")
    assert titles(body) == ["Introduction to Machine Learning Foundations"]

    body = run(headers, q="learning", type="paper", year_min=2050, year_max=2100)
    assert body["total"] == 0 and "No results" in body["message"]


def test_filters_only_browse(headers):
    body = run(headers, subject="Civil Engineering", page_size=50)
    assert body["total"] == 3 and all(h["score"] is None for h in body["results"])
    years = [h["year"] for h in body["results"]]
    assert years == sorted(years, reverse=True)  # newest first by default
    assert client.get("/search", params={"year_min": 2022, "year_max": 2020, "q": "x"}, headers=headers).status_code == 422


def test_sorting(headers):
    by_year = run(headers, q="engineering", sort="year", order="asc", page_size=50)
    years = [h["year"] for h in by_year["results"]]
    assert len(years) > 3 and years == sorted(years)
    by_title = run(headers, q="engineering", sort="title", page_size=50)
    ts = [t.lower() for t in titles(by_title)]
    assert ts == sorted(ts)
    desc = run(headers, q="engineering", sort="title", order="desc", page_size=50)
    assert titles(desc) == list(reversed(titles(by_title)))
    rel = run(headers, q="engineering", page_size=50)
    scores = [h["score"] for h in rel["results"]]
    assert scores == sorted(scores, reverse=True)


def test_pagination_is_consistent(headers):
    full = run(headers, q="engineering design systems", mode="semantic", page_size=50)
    assert full["total"] >= 4
    p1 = run(headers, q="engineering design systems", mode="semantic", page=1, page_size=2)
    p2 = run(headers, q="engineering design systems", mode="semantic", page=2, page_size=2)
    assert p1["total"] == p2["total"] == full["total"]
    assert titles(p1) + titles(p2) == titles(full)[:4]
    beyond = run(headers, q="engineering design systems", mode="semantic", page=99, page_size=2)
    assert beyond["results"] == [] and beyond["total"] == full["total"]


def test_invalid_params(headers):
    for params in ({"q": "x", "mode": "fuzzy"}, {"q": "x", "page": 0}, {"q": "x", "page_size": 500},
                   {"q": "x", "sort": "popularity"}, {"q": "x", "type": "magazine"}):
        assert client.get("/search", params=params, headers=headers).status_code == 422


def test_special_characters_do_not_break_search(headers):
    for q in ("c++ & (sql)", "'; DROP TABLE resources; --", '"unbalanced quote', "ünïcödé 数据库"):
        for mode in ("hybrid", "keyword", "semantic"):
            assert client.get("/search", params={"q": q, "mode": mode}, headers=headers).status_code == 200
    assert run(headers, q="Relational", mode="keyword")["total"] >= 1  # table still exists
