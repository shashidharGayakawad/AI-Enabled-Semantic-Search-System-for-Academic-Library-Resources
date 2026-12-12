"""copies per resource, borrow requests (loans) and notifications

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("resources", sa.Column("total_copies", sa.Integer, nullable=False, server_default="1"))
    op.create_check_constraint("ck_resources_total_copies", "resources", "total_copies >= 0")
    # Sample libraries hold several copies of books; other types start with one.
    op.execute("UPDATE resources SET total_copies = 3 WHERE type = 'book'")

    status = postgresql.ENUM("pending", "ready", "borrowed", "returned", "rejected", "cancelled", name="loan_status")
    op.create_table(
        "loans",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_id", sa.Integer, sa.ForeignKey("resources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", status, nullable=False, server_default="pending"),
        sa.Column("note", sa.String(500)),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("assigned_at", sa.DateTime(timezone=True)),
        sa.Column("collected_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_loans_user_id", "loans", ["user_id"])
    op.create_index("ix_loans_resource_id", "loans", ["resource_id"])
    op.create_index("ix_loans_status", "loans", ["status"])
    op.create_index(
        "uq_loans_active_user_resource", "loans", ["user_id", "resource_id"], unique=True,
        postgresql_where=sa.text("status IN ('pending', 'ready', 'borrowed')"),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("resource_id", sa.Integer, sa.ForeignKey("resources.id", ondelete="SET NULL")),
        sa.Column("loan_id", sa.Integer, sa.ForeignKey("loans.id", ondelete="SET NULL")),
        sa.Column("is_read", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("loans")
    op.execute("DROP TYPE IF EXISTS loan_status")
    op.drop_constraint("ck_resources_total_copies", "resources")
    op.drop_column("resources", "total_copies")
