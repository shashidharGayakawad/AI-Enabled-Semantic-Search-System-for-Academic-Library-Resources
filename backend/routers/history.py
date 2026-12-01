from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .. import auth, schemas
from ..database import get_db
from ..models import SearchHistory, User

router = APIRouter(prefix="/history", tags=["history"])


def record_query(db: Session, user_id: int, query: str) -> None:
    """Remember a search. Repeating the previous query just refreshes its timestamp."""
    query = query.strip()[:500]
    if not query:
        return
    last = db.scalar(
        select(SearchHistory).where(SearchHistory.user_id == user_id)
        .order_by(SearchHistory.id.desc()).limit(1)
    )
    if last and last.query.lower() == query.lower():
        last.query = query  # keep the user's latest spelling/capitalisation
        last.created_at = func.now()
    else:
        db.add(SearchHistory(user_id=user_id, query=query))
    db.commit()


@router.get("", response_model=list[schemas.HistoryOut])
def list_history(limit: int = 20, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    """The user's recent searches, newest first, each distinct query shown once."""
    limit = max(1, min(limit, 100))
    latest_ids = (
        select(func.max(SearchHistory.id))
        .where(SearchHistory.user_id == user.id)
        .group_by(func.lower(SearchHistory.query))
    )
    return db.scalars(
        select(SearchHistory).where(SearchHistory.id.in_(latest_ids))
        .order_by(SearchHistory.id.desc()).limit(limit)
    ).all()


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def clear_history(db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    db.execute(delete(SearchHistory).where(SearchHistory.user_id == user.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_history_entry(entry_id: int, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    """Removes the entry and any older repeats of the same query."""
    entry = db.scalar(select(SearchHistory).where(SearchHistory.id == entry_id, SearchHistory.user_id == user.id))
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "History entry not found")
    db.execute(delete(SearchHistory).where(
        SearchHistory.user_id == user.id, func.lower(SearchHistory.query) == entry.query.lower()))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
