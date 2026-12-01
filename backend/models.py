import enum

from sqlalchemy import (
    Computed, DateTime, Enum, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship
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
