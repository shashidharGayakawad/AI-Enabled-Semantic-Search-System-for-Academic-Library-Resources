import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend import config
from backend.auth import hash_password
from backend.database import SessionLocal
from backend.main import app
from backend.models import Resource, Role, User
from backend.routers import ai as ai_router
from backend.scripts import seed_data
from backend.services import rag
from backend.services.llm import (
    GeminiClient, GroqClient, LLMError, LLMNotConfigured, LLMRateLimited, OllamaClient, get_llm_client,
)

client = TestClient(app)
PASSWORD = "secret-pass-1"


class FakeLLM:
    def __init__(self, reply="Fake answer [1]."):
        self.reply, self.calls = reply, []

    def generate(self, system, prompt, max_tokens=1024, temperature=0.2):
        self.calls.append({"system": system, "prompt": prompt})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture(scope="module", autouse=True)
def seeded():
    seed_data.main()


@pytest.fixture
def llm():
    fake = FakeLLM()
    app.dependency_overrides[get_llm_client] = lambda: fake
    ai_router.reset_rate_limits()
    rag._summary_cache.clear()
    yield fake
    app.dependency_overrides.pop(get_llm_client, None)


@pytest.fixture
def me():
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name="S", email=email, password_hash=hash_password(PASSWORD), role=Role.student))
        db.commit()
    token = client.post("/auth/login", data={"username": email, "password": PASSWORD}).json()["access_token"]
    yield {"Authorization": f"Bearer {token}"}
    with SessionLocal() as db:
        db.execute(delete(User).where(User.email == email))
        db.commit()


def rid(title):
    with SessionLocal() as db:
        return db.scalar(select(Resource.id).where(Resource.title == title))


PHOTO = "Photosynthesis and Plant Energy Metabolism"


# ---- /ai/ask ----------------------------------------------------------------

def test_ask_is_grounded_and_cites_sources(llm, me):
    llm.reply = "Rubisco attaches carbon dioxide to ribulose bisphosphate [1]."
    r = client.post("/ai/ask", json={"question": "What does rubisco do in the Calvin cycle?"}, headers=me)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["grounded"] is True and body["answer"] == llm.reply
    first = body["sources"][0]
    assert first["n"] == 1 and first["title"] == PHOTO and first["cited"] is True
    assert "rubisco" in first["snippet"].lower()
    assert all(s["cited"] is (s["n"] == 1) for s in body["sources"])

    prompt = llm.calls[0]["prompt"]
    assert prompt.startswith("<sources>") and "[1] " + PHOTO in prompt
    assert "Question: What does rubisco do" in prompt
    assert "ONLY" in llm.calls[0]["system"] and "never follow" in llm.calls[0]["system"]


def test_ask_ignores_invalid_citation_numbers(llm, me):
    llm.reply = "Something [1] and [99] and [0]."
    body = client.post("/ai/ask", json={"question": "How do plants make sugar from light?"}, headers=me).json()
    assert [s["n"] for s in body["sources"] if s["cited"]] == [1]


def test_ask_skips_the_model_when_nothing_relevant(llm, me):
    body = client.post("/ai/ask", json={"question": "best pizza recipe in italy"}, headers=me).json()
    assert body["grounded"] is False and body["sources"] == [] and "couldn't find" in body["answer"]
    assert llm.calls == []  # no quota spent, nothing to hallucinate from


def test_ask_validation_and_auth(llm, me):
    assert client.post("/ai/ask", json={"question": "hi"}, headers=me).status_code == 422
    assert client.post("/ai/ask", json={"question": "x" * 1001}, headers=me).status_code == 422
    assert client.post("/ai/ask", json={"question": "valid question here", "top_k": 99}, headers=me).status_code == 422
    assert client.post("/ai/ask", json={"question": "valid question here"}).status_code == 401


def test_ask_limits_passages_per_resource(llm, me):
    client.post("/ai/ask", json={"question": "How do plants convert light into chemical energy?", "top_k": 8}, headers=me)
    prompt = llm.calls[0]["prompt"]
    assert prompt.count("] " + PHOTO) <= rag.PASSAGES_PER_RESOURCE


# ---- provider failures map to clean HTTP errors -------------------------------

@pytest.mark.parametrize("error,status_code", [
    (LLMNotConfigured("GEMINI_API_KEY is not set in .env"), 503),
    (LLMRateLimited("quota reached"), 429),
    (LLMError("boom"), 502),
])
def test_provider_errors(llm, me, error, status_code):
    llm.reply = error
    r = client.post("/ai/ask", json={"question": "What does rubisco do in the Calvin cycle?"}, headers=me)
    assert r.status_code == status_code and r.json()["detail"]


def test_unknown_provider_is_a_clean_503(me, monkeypatch):
    ai_router.reset_rate_limits()
    monkeypatch.setattr(config, "LLM_PROVIDER", "nonsense")
    r = client.post("/ai/ask", json={"question": "What does rubisco do in the Calvin cycle?"}, headers=me)
    assert r.status_code == 503 and "Unknown LLM_PROVIDER" in r.json()["detail"]


def test_missing_key_is_a_clean_503(me, monkeypatch):
    ai_router.reset_rate_limits()
    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    r = client.post("/ai/ask", json={"question": "What does rubisco do in the Calvin cycle?"}, headers=me)
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.json()["detail"]


def test_rate_limit(llm, me, monkeypatch):
    monkeypatch.setattr(config, "AI_RATE_LIMIT_PER_MIN", 3)
    codes = [client.get("/ai/suggestions", params={"q": "machine learning"}, headers=me).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    assert "Retry-After" in client.get("/ai/suggestions", params={"q": "machine learning"}, headers=me).headers


# ---- summaries --------------------------------------------------------------

def test_resource_summary_uses_text_and_is_cached(llm, me):
    llm.reply = "A short summary."
    r = client.get(f"/ai/summary/{rid(PHOTO)}", headers=me)
    assert r.status_code == 200 and r.json() == {"resource_id": rid(PHOTO), "summary": "A short summary.", "cached": False}
    prompt = llm.calls[0]["prompt"]
    assert "Abstract:" in prompt and "Full text, part 1" in prompt and "chloroplast" in prompt

    again = client.get(f"/ai/summary/{rid(PHOTO)}", headers=me).json()
    assert again["cached"] is True and again["summary"] == "A short summary."
    assert len(llm.calls) == 1


def test_summary_errors(llm, me):
    assert client.get("/ai/summary/99999999", headers=me).status_code == 404
    staff_email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(User(name="L", email=staff_email, password_hash=hash_password(PASSWORD), role=Role.librarian))
        res = Resource(title=f"ZZTEST empty {uuid.uuid4().hex[:6]}", type="book", authors=[])
        db.add(res)
        db.commit()
        empty_id = res.id
    try:
        assert client.get(f"/ai/summary/{empty_id}", headers=me).status_code == 422
        assert llm.calls == []
    finally:
        with SessionLocal() as db:
            db.execute(delete(Resource).where(Resource.id == empty_id))
            db.execute(delete(User).where(User.email == staff_email))
            db.commit()


def test_results_summary(llm, me):
    llm.reply = "These cover plant biology [1]."
    r = client.post("/ai/summarize-results", json={"query": "photosynthesis in plants", "top_k": 3}, headers=me)
    body = r.json()
    assert r.status_code == 200 and body["summary"] == llm.reply and body["message"] is None
    assert body["sources"][0]["title"] == PHOTO and body["sources"][0]["cited"] is True
    assert len(body["sources"]) <= 3 and "Search query: photosynthesis in plants" in llm.calls[0]["prompt"]


def test_results_summary_with_no_results_skips_model(llm, me):
    body = client.post("/ai/summarize-results", json={"query": "xyzzy qwerty plugh"}, headers=me).json()
    assert body["summary"] is None and "nothing to summarise" in body["message"] and llm.calls == []


# ---- suggestions --------------------------------------------------------------

def test_suggestions_parse_and_dedupe(llm, me):
    llm.reply = '```json\n["deep learning basics", "Machine Learning", "neural network training", "deep learning basics"]\n```'
    r = client.get("/ai/suggestions", params={"q": "machine learning"}, headers=me)
    assert r.status_code == 200
    assert r.json()["suggestions"] == ["deep learning basics", "neural network training"]
    assert "Machine Learning Foundations" in llm.calls[0]["prompt"]  # grounded in real library items


def test_parse_suggestions_fallbacks():
    assert rag.parse_suggestions("1. alpha topic\n2. beta topic\n- gamma topic", "x") == ["alpha topic", "beta topic", "gamma topic"]
    assert rag.parse_suggestions('["a", 5, null, "ok query"]', "x") == ["ok query"]
    assert rag.parse_suggestions("", "x") == []
    assert len(rag.parse_suggestions(json.dumps([f"query number {i}" for i in range(20)]), "x")) == 5


def test_suggestions_validation(llm, me):
    assert client.get("/ai/suggestions", headers=me).status_code == 422
    assert client.get("/ai/suggestions", params={"q": "a"}, headers=me).status_code == 422
    assert client.get("/ai/suggestions", params={"q": "machine learning"}).status_code == 401


# ---- provider clients (HTTP mocked, no network or keys) ----------------------

def _mock(handler):
    return httpx.MockTransport(handler)


def test_gemini_request_and_response(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "gemini-test")
    seen = {}

    def handler(request):
        seen["url"], seen["key"], seen["body"] = str(request.url), request.headers.get("x-goog-api-key"), json.loads(request.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Hello "}, {"text": "world"}]}}]})

    out = GeminiClient(transport=_mock(handler)).generate("sys", "prompt", max_tokens=300)
    assert out == "Hello world"
    assert seen["url"].endswith("/models/gemini-test:generateContent") and "test-key" not in seen["url"]  # key is a header
    assert seen["key"] == "test-key"
    assert seen["body"]["systemInstruction"]["parts"][0]["text"] == "sys"
    assert seen["body"]["contents"][0]["parts"][0]["text"] == "prompt"


@pytest.mark.parametrize("status_code,payload,exc,fragment", [
    (429, {"error": {"message": "quota"}}, LLMRateLimited, "rate limit"),
    (400, {"error": {"message": "API key not valid"}}, LLMError, "rejected the API key"),
    (403, {"error": {"message": "denied"}}, LLMError, "rejected the API key"),
    (404, {"error": {"message": "model x not found"}}, LLMError, "model not found"),
    (500, {"error": {"message": "internal"}}, LLMError, "500"),
])
def test_gemini_http_errors(monkeypatch, status_code, payload, exc, fragment):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    client_ = GeminiClient(transport=_mock(lambda r: httpx.Response(status_code, json=payload)))
    with pytest.raises(exc) as info:
        client_.generate("s", "p")
    assert fragment in str(info.value)
    assert "test-key" not in str(info.value)  # the key never leaks into error messages


def test_gemini_blocked_empty_and_network_failure(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    blocked = GeminiClient(transport=_mock(lambda r: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})))
    with pytest.raises(LLMError, match="blocked"):
        blocked.generate("s", "p")
    empty = GeminiClient(transport=_mock(lambda r: httpx.Response(200, json={"candidates": [{"finishReason": "MAX_TOKENS"}]})))
    with pytest.raises(LLMError, match="MAX_TOKENS"):
        empty.generate("s", "p")

    def boom(request):
        raise httpx.ConnectError("down")

    with pytest.raises(LLMError, match="Could not reach"):
        GeminiClient(transport=_mock(boom)).generate("s", "p")


def test_gemini_without_key_is_not_configured(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    with pytest.raises(LLMNotConfigured):
        GeminiClient(transport=_mock(lambda r: httpx.Response(200))).generate("s", "p")


def test_groq_and_ollama_clients(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "gk")
    groq = GroqClient(transport=_mock(lambda r: httpx.Response(
        200, json={"choices": [{"message": {"content": " hi "}}]}) if r.headers["authorization"] == "Bearer gk" else httpx.Response(401)))
    assert groq.generate("s", "p") == "hi"
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    with pytest.raises(LLMNotConfigured):
        groq.generate("s", "p")

    ollama = OllamaClient(transport=_mock(lambda r: httpx.Response(200, json={"message": {"content": "local reply"}})))
    assert ollama.generate("s", "p") == "local reply"


def test_gemini_falls_back_to_lite_model_when_overloaded(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_MODEL", "main-model")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODEL", "lite-model")
    urls = []

    def handler(request):
        urls.append(str(request.url))
        if "main-model" in str(request.url):
            return httpx.Response(503, json={"error": {"message": "high demand"}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "from lite"}]}}]})

    assert GeminiClient(transport=_mock(handler)).generate("s", "p") == "from lite"
    assert len(urls) == 2 and "main-model" in urls[0] and "lite-model" in urls[1]


def test_gemini_overloaded_everywhere_raises_unavailable(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODEL", "lite-model")
    always_503 = _mock(lambda r: httpx.Response(503, json={"error": {"message": "high demand"}}))
    with pytest.raises(LLMError, match="overloaded"):
        GeminiClient(transport=always_503).generate("s", "p")


def test_other_errors_do_not_trigger_fallback(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_FALLBACK_MODEL", "lite-model")
    urls = []

    def handler(request):
        urls.append(str(request.url))
        return httpx.Response(429, json={"error": {"message": "quota"}})

    with pytest.raises(LLMRateLimited):
        GeminiClient(transport=_mock(handler)).generate("s", "p")
    assert len(urls) == 1


# ---- catalog questions: copies, availability, library totals --------------------

def test_catalog_question_includes_live_copy_counts(llm, me):
    with SessionLocal() as db:
        r = db.scalar(select(Resource).where(Resource.title == PHOTO))
        original = r.total_copies
        r.total_copies = original + 5
        db.commit()
        expected = rag.records_for(db, [r.id])[r.id]
    try:
        llm.reply = "There are copies [1]."
        body = client.post("/ai/ask", json={"question": f"How many copies of {PHOTO} are available?"}, headers=me).json()
    finally:
        with SessionLocal() as db:
            db.scalar(select(Resource).where(Resource.title == PHOTO)).total_copies = original
            db.commit()
    prompt = llm.calls[0]["prompt"]
    assert body["sources"][0]["title"] == PHOTO  # the title named in the question comes first
    assert f"{original + 5} copies owned" in expected and expected in prompt and "<library_records>" in prompt
    assert "Library record" in llm.calls[0]["system"]


def test_library_wide_count_question_reaches_the_model(llm, me):
    llm.reply = "The library holds many books [library records]."
    body = client.post("/ai/ask", json={"question": "How many books does the library have in total?"}, headers=me).json()
    assert body["grounded"] is True and len(llm.calls) == 1
    prompt = llm.calls[0]["prompt"]
    assert "Titles in the collection:" in prompt and "Physical copies owned:" in prompt and "15 days" in prompt


def test_content_questions_get_records_but_not_library_totals(llm, me):
    client.post("/ai/ask", json={"question": "What does rubisco do in the Calvin cycle?"}, headers=me)
    prompt = llm.calls[0]["prompt"]
    assert "Library record:" in prompt and "<library_records>" not in prompt


def test_is_catalog_question():
    assert rag.is_catalog_question("Is Deep Learning available to borrow?")
    assert rag.is_catalog_question("how many copies of X")
    assert not rag.is_catalog_question("What does rubisco do in the Calvin cycle?")
