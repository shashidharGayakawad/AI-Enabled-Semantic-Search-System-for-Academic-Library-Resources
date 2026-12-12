"""Borrowing: users queue for a resource, librarians assign copies, users collect and return them.

Lifecycle:  pending --assign--> ready --collect--> borrowed --return--> returned
            pending --reject--> rejected,  pending/ready --cancel--> cancelled
A copy is taken off the shelf while a loan is `ready` or `borrowed` (see Resource.available_copies).
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .. import auth, config, schemas
from ..database import get_db
from ..models import ACTIVE_LOAN_STATUSES, COPY_HOLDING_STATUSES, Loan, LoanStatus, Notification, Resource, Role, User

router = APIRouter(prefix="/loans", tags=["loans"])

# Which statuses each staff view shows, and in what order.
VIEWS = {
    "pending": ([LoanStatus.pending], Loan.requested_at.asc()),
    "ready": ([LoanStatus.ready], Loan.assigned_at.asc()),
    "borrowed": ([LoanStatus.borrowed], Loan.due_at.asc()),
    "history": ([LoanStatus.returned, LoanStatus.rejected, LoanStatus.cancelled], Loan.closed_at.desc()),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fmt(d: datetime) -> str:
    return d.strftime("%d %b %Y")


def _notify(db: Session, loan: Loan, message: str) -> None:
    db.add(Notification(user_id=loan.user_id, resource_id=loan.resource_id, loan_id=loan.id, message=message))


def _queue_positions(db: Session, loans: list[Loan]) -> dict[int, int]:
    """Place in line (1 = next) of each pending loan among the pending loans for the same resource."""
    pending = [l for l in loans if l.status == LoanStatus.pending]
    if not pending:
        return {}
    ahead = Loan.__table__.alias("ahead")
    rows = db.execute(
        select(Loan.id, func.count(ahead.c.id))
        .join(ahead, and_(
            ahead.c.resource_id == Loan.resource_id,
            ahead.c.status == LoanStatus.pending.value,
            tuple_(ahead.c.requested_at, ahead.c.id) <= tuple_(Loan.requested_at, Loan.id),
        ))
        .where(Loan.id.in_([l.id for l in pending]))
        .group_by(Loan.id)
    ).all()
    return {loan_id: n for loan_id, n in rows}


def to_out(db: Session, loans: list[Loan]) -> list[schemas.LoanOut]:
    positions = _queue_positions(db, loans)
    now = _now()
    out = []
    for l in loans:
        item = schemas.LoanOut.model_validate(l)
        item.queue_position = positions.get(l.id)
        item.overdue = l.status == LoanStatus.borrowed and l.due_at is not None and l.due_at < now
        out.append(item)
    return out


def _load(db: Session, loan_id: int, lock: bool = False) -> Loan:
    q = select(Loan).where(Loan.id == loan_id).options(joinedload(Loan.resource), joinedload(Loan.user))
    if lock:
        q = select(Loan).where(Loan.id == loan_id).with_for_update()
    loan = db.scalar(q)
    if not loan:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    return loan


def _require_status(loan: Loan, *allowed: LoanStatus) -> None:
    if loan.status not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {loan.status.value}")


def _reload(db: Session, loan_id: int) -> schemas.LoanOut:
    db.expire_all()
    return to_out(db, [_load(db, loan_id)])[0]


# ---- for every signed-in user ----

@router.post("", response_model=schemas.LoanOut, status_code=status.HTTP_201_CREATED)
def request_loan(data: schemas.LoanCreate, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    resource = db.get(Resource, data.resource_id)
    if not resource:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    if resource.total_copies <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "The library holds no physical copies of this resource")
    loan = Loan(user_id=user.id, resource_id=resource.id, status=LoanStatus.pending)
    db.add(loan)
    try:
        db.commit()
    except IntegrityError:  # the partial unique index: one open request per person per resource
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an open request for this resource")
    return _reload(db, loan.id)


@router.get("/mine", response_model=list[schemas.LoanOut])
def my_loans(db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    loans = db.scalars(
        select(Loan).where(Loan.user_id == user.id)
        .options(joinedload(Loan.resource), joinedload(Loan.user))
        .order_by(Loan.requested_at.desc()).limit(200)
    ).all()
    return to_out(db, list(loans))


@router.post("/{loan_id}/cancel", response_model=schemas.LoanOut)
def cancel_loan(loan_id: int, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    """The borrower withdraws a request, or a librarian cancels one, before the copy is collected."""
    loan = _load(db, loan_id, lock=True)
    is_staff = user.role in (Role.librarian, Role.admin)
    if loan.user_id != user.id and not is_staff:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    _require_status(loan, LoanStatus.pending, LoanStatus.ready)
    loan.status = LoanStatus.cancelled
    loan.closed_at = _now()
    if loan.user_id != user.id:
        _notify(db, loan, f"Your request for “{loan.resource.title}” was cancelled by the library.")
    db.commit()
    return _reload(db, loan_id)


# ---- librarians and admins ----

@router.get("", response_model=list[schemas.LoanOut])
def list_loans(
    view: str = Query("pending", pattern="^(pending|ready|borrowed|history)$"),
    resource_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(auth.require_staff),
):
    statuses, order = VIEWS[view]
    q = (
        select(Loan).where(Loan.status.in_(statuses))
        .options(joinedload(Loan.resource), joinedload(Loan.user))
        .order_by(order, Loan.id).limit(300)
    )
    if resource_id is not None:
        q = q.where(Loan.resource_id == resource_id)
    return to_out(db, list(db.scalars(q).all()))


@router.get("/counts")
def loan_counts(db: Session = Depends(get_db), _: User = Depends(auth.require_staff)):
    """Number of loans in each open state, for the tab badges on the librarian page."""
    rows = db.execute(
        select(Loan.status, func.count()).where(Loan.status.in_(ACTIVE_LOAN_STATUSES)).group_by(Loan.status)
    ).all()
    counts = {s.value: 0 for s in ACTIVE_LOAN_STATUSES}
    counts.update({s.value: n for s, n in rows})
    counts["overdue"] = db.scalar(
        select(func.count()).select_from(Loan).where(Loan.status == LoanStatus.borrowed, Loan.due_at < _now())
    )
    return counts


@router.post("/{loan_id}/assign", response_model=schemas.LoanOut)
def assign_loan(loan_id: int, db: Session = Depends(get_db), _: User = Depends(auth.require_staff)):
    """Reserve a copy for this requester and tell them to collect it."""
    loan = _load(db, loan_id, lock=True)
    _require_status(loan, LoanStatus.pending)
    # Lock the resource row so two librarians cannot hand out the last copy at the same time.
    total = db.scalar(select(Resource.total_copies).where(Resource.id == loan.resource_id).with_for_update())
    held = db.scalar(
        select(func.count()).select_from(Loan)
        .where(Loan.resource_id == loan.resource_id, Loan.status.in_(COPY_HOLDING_STATUSES))
    )
    if total - held <= 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "No copies are available right now")
    now = _now()
    loan.status = LoanStatus.ready
    loan.assigned_at = now
    loan.due_at = now + timedelta(days=config.LOAN_DAYS)  # provisional; restarts when the copy is collected
    title = db.scalar(select(Resource.title).where(Resource.id == loan.resource_id))
    _notify(db, loan, (
        f"Good news! A copy of “{title}” is reserved for you. Please collect it from the library desk. "
        f"The loan period is {config.LOAN_DAYS} days from collection."
    ))
    db.commit()
    return _reload(db, loan_id)


@router.post("/{loan_id}/reject", response_model=schemas.LoanOut)
def reject_loan(
    loan_id: int, data: schemas.LoanDecision | None = None,
    db: Session = Depends(get_db), _: User = Depends(auth.require_staff),
):
    loan = _load(db, loan_id, lock=True)
    _require_status(loan, LoanStatus.pending)
    loan.status = LoanStatus.rejected
    loan.closed_at = _now()
    loan.note = ((data.note or "").strip() or None) if data else None
    title = db.scalar(select(Resource.title).where(Resource.id == loan.resource_id))
    reason = f" Reason: {loan.note}" if loan.note else ""
    _notify(db, loan, f"Your request to borrow “{title}” was declined.{reason}")
    db.commit()
    return _reload(db, loan_id)


@router.post("/{loan_id}/collect", response_model=schemas.LoanOut)
def collect_loan(loan_id: int, db: Session = Depends(get_db), _: User = Depends(auth.require_staff)):
    """The borrower picked the copy up: the 15-day loan period starts now."""
    loan = _load(db, loan_id, lock=True)
    _require_status(loan, LoanStatus.ready)
    now = _now()
    loan.status = LoanStatus.borrowed
    loan.collected_at = now
    loan.due_at = now + timedelta(days=config.LOAN_DAYS)
    title = db.scalar(select(Resource.title).where(Resource.id == loan.resource_id))
    _notify(db, loan, f"You have borrowed “{title}”. Please return it by {_fmt(loan.due_at)}.")
    db.commit()
    return _reload(db, loan_id)


@router.post("/{loan_id}/return", response_model=schemas.LoanOut)
def return_loan(loan_id: int, db: Session = Depends(get_db), _: User = Depends(auth.require_staff)):
    loan = _load(db, loan_id, lock=True)
    _require_status(loan, LoanStatus.borrowed)
    loan.status = LoanStatus.returned
    loan.closed_at = _now()
    title = db.scalar(select(Resource.title).where(Resource.id == loan.resource_id))
    _notify(db, loan, f"Thanks for returning “{title}”.")
    db.commit()
    return _reload(db, loan_id)
