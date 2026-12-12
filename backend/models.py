import enum

from sqlalchemy import (
    Boolean, Computed, DateTime, Enum, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func, select, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from .database import Base

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2


class Role(str, enum.Enum):
    student = "student"
    librarian = "librarian"
    admin = "admin"


class ResourceType(str, enum.Enum):
    book = "book"
    paper = "paper"
    thesis = "thesis"
    journal = "journal"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"), default=Role.student, server_default=Role.student.value)
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

    bookmarks = relationship("Bookmark", back_populates="user", cascade="all, delete-orphan")
    searches = relationship("SearchHistory", back_populates="user", cascade="all, delete-orphan")


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(500), index=True)
    authors: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    abstract: Mapped[str | None] = mapped_column(Text)
    year: Mapped[int | None] = mapped_column(Integer, index=True)
    subject: Mapped[str | None] = mapped_column(String(100), index=True)
    type: Mapped[ResourceType] = mapped_column(Enum(ResourceType, name="resource_type"), index=True)
    identifier: Mapped[str | None] = mapped_column(String(100), unique=True)  # ISBN or DOI
    department: Mapped[str | None] = mapped_column(String(100), index=True)
    file_path: Mapped[str | None] = mapped_column(String(500))
    total_copies: Mapped[int] = mapped_column(Integer, default=1, server_default="1")  # physical copies owned
    abstract_embedding = mapped_column(Vector(EMBEDDING_DIM))
    # Generated column for keyword search over title, authors, abstract
    search_vector = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(immutable_array_to_string(authors), '')), 'B') || "
            "setweight(to_tsvector('english', coalesce(abstract, '')), 'C')",
            persisted=True,
        ),
    )
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    chunks = relationship("Chunk", back_populates="resource", cascade="all, delete-orphan")

    @property
    def has_file(self) -> bool:
        return bool(self.file_path)

    __table_args__ = (
        Index("ix_resources_search_vector", "search_vector", postgresql_using="gin"),
        Index(
            "ix_resources_abstract_embedding", "abstract_embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"abstract_embedding": "vector_cosine_ops"},
        ),
    )


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding = mapped_column(Vector(EMBEDDING_DIM))

    resource = relationship("Resource", back_populates="chunks")

    __table_args__ = (
        Index(
            "ix_chunks_embedding", "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class Bookmark(Base):
    __tablename__ = "bookmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"))
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="bookmarks")
    resource = relationship("Resource")

    __table_args__ = (UniqueConstraint("user_id", "resource_id", name="uq_bookmark_user_resource"),)


class SearchHistory(Base):
    __tablename__ = "search_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    query: Mapped[str] = mapped_column(String(500))
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="searches")


class LoanStatus(str, enum.Enum):
    pending = "pending"      # in the queue, waiting for a librarian
    ready = "ready"          # a copy is reserved; the user has been told to collect it
    borrowed = "borrowed"    # collected; due back LOAN_DAYS after collection
    returned = "returned"
    rejected = "rejected"
    cancelled = "cancelled"


ACTIVE_LOAN_STATUSES = (LoanStatus.pending, LoanStatus.ready, LoanStatus.borrowed)
COPY_HOLDING_STATUSES = (LoanStatus.ready, LoanStatus.borrowed)  # these take a copy off the shelf


class Loan(Base):
    """A request to borrow a resource, followed through to its return."""
    __tablename__ = "loans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    status: Mapped[LoanStatus] = mapped_column(
        Enum(LoanStatus, name="loan_status"), default=LoanStatus.pending, server_default=LoanStatus.pending.value,
    )
    note: Mapped[str | None] = mapped_column(String(500))
    requested_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())
    assigned_at: Mapped["DateTime | None"] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped["DateTime | None"] = mapped_column(DateTime(timezone=True))
    due_at: Mapped["DateTime | None"] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped["DateTime | None"] = mapped_column(DateTime(timezone=True))  # returned, rejected or cancelled

    user = relationship("User")
    resource = relationship("Resource")

    __table_args__ = (
        # One open request per person per resource.
        Index(
            "uq_loans_active_user_resource", "user_id", "resource_id", unique=True,
            postgresql_where=text("status IN ('pending', 'ready', 'borrowed')"),
        ),
        Index("ix_loans_status", "status"),
    )


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message: Mapped[str] = mapped_column(String(1000))
    resource_id: Mapped[int | None] = mapped_column(ForeignKey("resources.id", ondelete="SET NULL"))
    loan_id: Mapped[int | None] = mapped_column(ForeignKey("loans.id", ondelete="SET NULL"))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped["DateTime"] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Copies on the shelf: owned copies minus those reserved for pickup or out on loan. Computed in SQL with
# every Resource load, so the number is always current and cannot drift from the loans table.
Resource.available_copies = column_property(
    Resource.total_copies - select(func.count(Loan.id))
    .where(Loan.resource_id == Resource.id, Loan.status.in_(COPY_HOLDING_STATUSES))
    .correlate_except(Loan)
    .scalar_subquery()
)
