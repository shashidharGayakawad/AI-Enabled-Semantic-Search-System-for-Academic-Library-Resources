from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import auth, schemas
from ..database import get_db
from ..models import Role, User

router = APIRouter(prefix="/users", tags=["users"])

LAST_ADMIN_MESSAGE = "This is the only admin account. Make someone else an admin first, then this one can be changed or removed."


def _admins_locked(db: Session) -> list[User]:
    """All admin accounts, with their rows locked until the transaction ends. The lock stops two admins
    from demoting or deleting each other at the same moment and leaving the system with no admin."""
    return list(db.scalars(select(User).where(User.role == Role.admin).with_for_update()).all())


def _ensure_not_last_admin(db: Session, user: User) -> None:
    """Refuse to demote or delete the only remaining admin. Any admin, including the one making the
    request, may be demoted or deleted as long as at least one other admin remains."""
    if user.role == Role.admin and len(_admins_locked(db)) <= 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=LAST_ADMIN_MESSAGE)


@router.get("", response_model=list[schemas.UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(auth.require_admin)):
    return db.scalars(select(User).order_by(User.id)).all()


@router.patch("/{user_id}/role", response_model=schemas.UserOut)
def update_role(
    user_id: int,
    data: schemas.RoleUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(auth.require_admin),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if data.role != Role.admin:
        _ensure_not_last_admin(db, user)
    user.role = data.role
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, db: Session = Depends(get_db), _: User = Depends(auth.require_admin)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    _ensure_not_last_admin(db, user)
    db.delete(user)
    db.commit()
