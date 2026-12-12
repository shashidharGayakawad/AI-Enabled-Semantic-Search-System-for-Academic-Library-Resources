import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from .. import auth, config, schemas, storage
from ..database import get_db
from ..models import ACTIVE_LOAN_STATUSES, COPY_HOLDING_STATUSES, Bookmark, Chunk, Loan, LoanStatus, Resource, User
from ..services import ingestion
from . import loans

router = APIRouter(prefix="/resources", tags=["resources"])

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md"}


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def _clean_identifier(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _check_duplicate(db: Session, title: str, year: int | None, identifier: str | None, exclude_id: int | None = None):
    """Reject a resource that has the same identifier, or the same title and year, as an existing one."""
    if identifier:
        q = select(Resource.id).where(func.lower(Resource.identifier) == identifier.lower())
        if exclude_id:
            q = q.where(Resource.id != exclude_id)
        if db.scalar(q):
            raise HTTPException(status.HTTP_409_CONFLICT, "A resource with this ISBN/DOI already exists")
    q = select(Resource.id).where(
        func.regexp_replace(func.lower(Resource.title), r"[^a-z0-9]+", " ", "g") == _norm_title(title),
        Resource.year.is_not_distinct_from(year),
    )
    if exclude_id:
        q = q.where(Resource.id != exclude_id)
    if db.scalar(q):
        raise HTTPException(status.HTTP_409_CONFLICT, "A resource with the same title and year already exists")


def _get_or_404(db: Session, resource_id: int) -> Resource:
    resource = db.get(Resource, resource_id)
    if not resource:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Resource not found")
    return resource


def _remove_file(stored: str | None) -> None:
    storage.remove(stored)


@router.post("", response_model=schemas.ResourceOut, status_code=status.HTTP_201_CREATED)
def create_resource(
    data: schemas.ResourceCreate,
    db: Session = Depends(get_db),
    _: User = Depends(auth.require_staff),
):
    identifier = _clean_identifier(data.identifier)
    _check_duplicate(db, data.title, data.year, identifier)
    resource = Resource(**data.model_dump(exclude={"identifier"}), identifier=identifier)
    ingestion.embed_abstract(resource)
    db.add(resource)
    db.commit()
    db.refresh(resource)
    return resource


@router.get("", response_model=schemas.ResourceList)
def list_resources(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
    _: User = Depends(auth.get_current_user),
):
    limit = max(1, min(limit, 100))
    total = db.scalar(select(func.count()).select_from(Resource))
    items = db.scalars(select(Resource).order_by(Resource.id.desc()).offset(max(skip, 0)).limit(limit)).all()
    return {"total": total, "items": items}


@router.get("/{resource_id}", response_model=schemas.ResourceDetail)
def get_resource(resource_id: int, db: Session = Depends(get_db), user: User = Depends(auth.get_current_user)):
    resource = _get_or_404(db, resource_id)
    detail = schemas.ResourceDetail.model_validate(resource)
    detail.is_bookmarked = db.scalar(
        select(Bookmark.id).where(Bookmark.user_id == user.id, Bookmark.resource_id == resource.id)
    ) is not None
    detail.chunk_count = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.resource_id == resource.id))
    detail.queue_length = db.scalar(
        select(func.count()).select_from(Loan).where(Loan.resource_id == resource.id, Loan.status == LoanStatus.pending)
    )
    my_loan = db.scalar(
        select(Loan).where(Loan.user_id == user.id, Loan.resource_id == resource.id, Loan.status.in_(ACTIVE_LOAN_STATUSES))
    )
    if my_loan:
        detail.my_loan = loans.to_out(db, [my_loan])[0]
    return detail


MIN_SIMILARITY = 0.30  # below this, two abstracts are not considered related


@router.get("/{resource_id}/similar", response_model=list[schemas.SimilarHit])
def similar_resources(
    resource_id: int,
    limit: int = 5,
    db: Session = Depends(get_db),
    _: User = Depends(auth.get_current_user),
):
    """'More like this': nearest neighbours of the resource's abstract embedding."""
    resource = _get_or_404(db, resource_id)
    if resource.abstract_embedding is None:
        return []
    limit = max(1, min(limit, 20))
    dist = Resource.abstract_embedding.cosine_distance(resource.abstract_embedding)
    rows = db.execute(
        select(Resource, (1 - dist).label("score"))
        .where(Resource.id != resource.id, Resource.abstract_embedding.is_not(None))
        .options(defer(Resource.abstract_embedding), defer(Resource.search_vector))
        .order_by(dist).limit(limit)
    ).all()
    return [
        schemas.SimilarHit(**schemas.ResourceOut.model_validate(r).model_dump(), score=round(float(s), 4))
        for r, s in rows if s >= MIN_SIMILARITY
    ]


@router.patch("/{resource_id}", response_model=schemas.ResourceOut)
def update_resource(
    resource_id: int,
    data: schemas.ResourceUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(auth.require_staff),
):
    resource = _get_or_404(db, resource_id)
    changes = data.model_dump(exclude_unset=True)
    if "type" in changes and changes["type"] is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "type cannot be null")
    if "title" in changes and changes["title"] is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "title cannot be null")
    if "authors" in changes and changes["authors"] is None:
        changes["authors"] = []
    if "total_copies" in changes:
        if changes["total_copies"] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "total_copies cannot be null")
        held = db.scalar(
            select(func.count()).select_from(Loan)
            .where(Loan.resource_id == resource.id, Loan.status.in_(COPY_HOLDING_STATUSES))
        )
        if changes["total_copies"] < held:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"{held} cop{'y is' if held == 1 else 'ies are'} reserved or on loan; total copies cannot be lower than that",
            )
    if "identifier" in changes:
        changes["identifier"] = _clean_identifier(changes["identifier"])

    _check_duplicate(
        db,
        changes.get("title", resource.title),
        changes["year"] if "year" in changes else resource.year,
        changes["identifier"] if "identifier" in changes else resource.identifier,
        exclude_id=resource.id,
    )
    for field, value in changes.items():
        setattr(resource, field, value)
    # The abstract embedding is built from title + abstract: refresh it when either changes.
    if "title" in changes or "abstract" in changes:
        ingestion.embed_abstract(resource)
    db.commit()
    db.refresh(resource)
    return resource


@router.delete("/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resource(resource_id: int, db: Session = Depends(get_db), _: User = Depends(auth.require_staff)):
    resource = _get_or_404(db, resource_id)
    file_path = resource.file_path
    db.delete(resource)
    db.commit()
    _remove_file(file_path)


@router.post("/{resource_id}/file", response_model=schemas.ResourceOut)
def upload_file(
    resource_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(auth.require_staff),
):
    resource = _get_or_404(db, resource_id)
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF, TXT or MD files are accepted")

    upload_dir = Path(config.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / f"{uuid.uuid4().hex}{suffix}"
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    size = 0
    with dest.open("wb") as out:
        while block := file.file.read(1024 * 1024):
            size += len(block)
            if size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File exceeds {config.MAX_UPLOAD_MB} MB")
            out.write(block)

    try:
        ingestion.ingest_file(db, resource, dest)
    except ingestion.UnreadableFileError as exc:
        dest.unlink(missing_ok=True)
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
    except Exception:
        dest.unlink(missing_ok=True)
        db.rollback()
        raise

    old_file = resource.file_path
    resource.file_path = dest.name  # store the name only; see backend/storage.py
    db.commit()
    db.refresh(resource)
    if old_file and storage.resolve(old_file) != storage.resolve(dest.name):
        _remove_file(old_file)
    return resource


@router.get("/{resource_id}/file")
def download_file(resource_id: int, db: Session = Depends(get_db), _: User = Depends(auth.get_current_user)):
    resource = _get_or_404(db, resource_id)
    path = storage.resolve(resource.file_path)
    if path is None or not path.exists():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No file attached to this resource")
    return FileResponse(path, filename=f"{_norm_title(resource.title).replace(' ', '_')[:60]}{path.suffix}")
