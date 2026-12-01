from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth, schemas
from ..database import get_db
from ..models import Bookmark, ResourceType, User
from ..services import search as search_service
from .history import record_query

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=schemas.SearchResponse)
def search(
    q: str = Query("", max_length=500, description="Natural-language query, title, author, ISBN or DOI"),
    mode: Literal["hybrid", "semantic", "keyword"] = "hybrid",
    year_min: int | None = Query(None, ge=1000, le=2100),
    year_max: int | None = Query(None, ge=1000, le=2100),
    subject: str | None = None,
    type: ResourceType | None = None,
    author: str | None = None,
    department: str | None = None,
    sort: Literal["relevance", "year", "title"] = "relevance",
    order: Literal["asc", "desc"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    filters = search_service.Filters(
        year_min=year_min, year_max=year_max, subject=subject or None,
        type=type, author=author or None, department=department or None,
    )
    if not q.strip() and not filters.any():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Enter a search query (or choose at least one filter to browse).",
        )
    if year_min is not None and year_max is not None and year_min > year_max:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "year_min cannot be greater than year_max")
    response = search_service.search(db, q, mode, filters, sort, order, page, page_size)
    ids = [h["id"] for h in response["results"]]
    if ids:
        marked = set(db.scalars(select(Bookmark.resource_id).where(
            Bookmark.user_id == user.id, Bookmark.resource_id.in_(ids))))
        for hit in response["results"]:
            hit["is_bookmarked"] = hit["id"] in marked
    if q.strip() and page == 1:  # paging through results is not a new search
        record_query(db, user.id, q)
    return response
