"""initial schema: users, resources, chunks, bookmarks, search_history

Revision ID: 0001
Revises:
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DIM = 384


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # array_to_string is only STABLE; wrap it so it can be used in a generated column.
    op.execute(
        "CREATE FUNCTION immutable_array_to_string(text[]) RETURNS text "
        "LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT array_to_string($1, ' ') $$"
    )

    role = postgresql.ENUM("student", "librarian", "admin", name="role")
    rtype = postgresql.ENUM("book", "paper", "thesis", "journal", name="resource_type")

    op.create_table(
        "users",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("email", sa.String(100), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", role, nullable=False, server_default="student"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "resources",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("authors", postgresql.ARRAY(sa.String), nullable=False, server_default="{}"),
        sa.Column("abstract", sa.Text),
        sa.Column("year", sa.Integer),
        sa.Column("subject", sa.String(100)),
        sa.Column("type", rtype, nullable=False),
        sa.Column("identifier", sa.String(100), unique=True),
        sa.Column("department", sa.String(100)),
        sa.Column("file_path", sa.String(500)),
        sa.Column("abstract_embedding", Vector(DIM)),
        sa.Column(
            "search_vector", postgresql.TSVECTOR,
            sa.Computed(
                "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
                "setweight(to_tsvector('english', coalesce(immutable_array_to_string(authors), '')), 'B') || "
                "setweight(to_tsvector('english', coalesce(abstract, '')), 'C')",
                persisted=True,
            ),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    for col in ("id", "title", "year", "subject", "type", "department"):
        op.create_index(f"ix_resources_{col}", "resources", [col])
    op.create_index("ix_resources_search_vector", "resources", ["search_vector"], postgresql_using="gin")
    op.execute(
        "CREATE INDEX ix_resources_abstract_embedding ON resources "
        "USING hnsw (abstract_embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )

    op.create_table(
        "chunks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("resource_id", sa.Integer, sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", Vector(DIM)),
    )
    op.create_index("ix_chunks_resource_id", "chunks", ["resource_id"])
    op.execute(
        "CREATE INDEX ix_chunks_embedding ON chunks "
        "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )

    op.create_table(
        "bookmarks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_id", sa.Integer, sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "resource_id", name="uq_bookmark_user_resource"),
    )
    op.create_index("ix_bookmarks_user_id", "bookmarks", ["user_id"])

    op.create_table(
        "search_history",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("query", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_search_history_user_id", "search_history", ["user_id"])


def downgrade() -> None:
    for t in ("search_history", "bookmarks", "chunks", "resources", "users"):
        op.drop_table(t)
    op.execute("DROP TYPE IF EXISTS resource_type")
    op.execute("DROP TYPE IF EXISTS role")
    op.execute("DROP FUNCTION IF EXISTS immutable_array_to_string(text[])")
