import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import auth, config, schemas
from ..database import get_db
from ..models import Resource, User
from ..services import rag
from ..services.llm import LLMClient, LLMError, LLMNotConfigured, LLMRateLimited, get_llm_client

router = APIRouter(prefix="/ai", tags=["ai"])

_calls: dict[int, deque] = defaultdict(deque)


def reset_rate_limits() -> None:
    _calls.clear()


def ai_user(user: User = Depends(auth.get_current_user)) -> User:
    """Login + a small per-user rate limit, so one user cannot burn the shared free-tier quota."""
    now = time.monotonic()
    window = _calls[user.id]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= config.AI_RATE_LIMIT_PER_MIN:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many AI requests. Limit is {config.AI_RATE_LIMIT_PER_MIN} per minute; try again shortly.",
            headers={"Retry-After": str(int(60 - (now - window[0])) + 1)},
        )
    window.append(now)
    return user


def _llm_call(fn, *args, **kwargs):
    """Run a model-backed function and turn provider failures into clean HTTP errors."""
    try:
        return fn(*args, **kwargs)
    except LLMNotConfigured as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"AI features are not configured: {exc}")
    except LLMRateLimited as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc))
    except LLMError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"The AI service failed: {exc}")


@router.post("/ask", response_model=schemas.AskResponse)
def ask(
    data: schemas.AskRequest,
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
    _: User = Depends(ai_user),
):
    """Answer a question from the library's own content, with numbered citations."""
    return _llm_call(rag.answer_question, db, llm, data.question.strip(), data.top_k)


@router.get("/summary/{resource_id}", response_model=schemas.SummaryResponse)
def resource_summary(
    resource_id: int,
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
    _: User = Depends(ai_user),
):
    resource = db.get(Resource, resource_id)
    if not resource:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    result = _llm_call(rag.summarize_resource, db, llm, resource)
    if result is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This resource has no abstract or text to summarise")
    return result


@router.post("/summarize-results", response_model=schemas.ResultsSummaryResponse)
def summarize_results(
    data: schemas.ResultsSummaryRequest,
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
    _: User = Depends(ai_user),
):
    """A short overview of what the top search results for a query cover."""
    return _llm_call(rag.summarize_results, db, llm, data.query.strip(), data.top_k)


@router.get("/suggestions", response_model=schemas.SuggestionsResponse)
def suggestions(
    q: str = Query(..., min_length=2, max_length=200),
    db: Session = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
    _: User = Depends(ai_user),
):
    """Related search queries to try next."""
    q = q.strip()
    return {"query": q, "suggestions": _llm_call(rag.suggest_queries, db, llm, q)}
