from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from .. import auth, schemas
from ..database import get_db
from ..models import Bookmark, Resource, User

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])


@router.get("", response_model=schemas.BookmarkList)
def list_bookmarks(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: User = Depends(auth.get_current_user),
):
    limit = max(1, min(limit, 100))
    total = db.scalar(select(func.count()).select_from(Bookmark).where(Bookmark.user_id == user.id))
    rows = db.execute(
        select(Resource, Bookmark.created_at)
        .join(Bookmark, Bookmark.resource_id == Resource.id)
        .where(Bookmark.user_id == user.id)
        .options(defer(Resource.abstract_embedding), defer(Resource.search_vector))
        .order_by(Bookmark.created_at.desc(), Bookmark.id.desc())
        .offset(max(skip, 0)).limit(limit)
    ).all()
    items = [
        schemas.BookmarkOut(**schemas.ResourceOut.model_validate(r).model_dump(), bookmarked_at=at)
        for r, at in rows
    ]
    return {"total": total, "items": items}


@router.put("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def add_bookmark(resource_id: int, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    """Idempotent: bookmarking something already bookmarked is a no-op."""
    if not db.get(Resource, resource_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    exists = db.scalar(select(Bookmark.id).where(Bookmark.user_id == user.id, Bookmark.resource_id == resource_id))
    if not exists:
        db.add(Bookmark(user_id=user.id, resource_id=resource_id))
        try:
            db.commit()
        except IntegrityError:  # concurrent duplicate request: the unique constraint already holds
            db.rollback()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_bookmark(resource_id: int, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    """Idempotent: removing a bookmark that does not exist is a no-op."""
    bookmark = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.resource_id == resource_id))
    if bookmark:
        db.delete(bookmark)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
