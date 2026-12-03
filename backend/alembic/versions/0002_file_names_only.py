"""store uploaded files by name only

Older rows held a machine-specific path ("uploads\\abc.pdf" on Windows, "/app/uploads/abc.pdf" in Docker),
so a file attached in one environment could not be found from the other. Keep only the file name; the
application resolves it inside UPLOAD_DIR (see backend/storage.py).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop everything up to the last "/" or "\" (the pattern is a regex character class: [\\/]).
    op.execute(r"""
        UPDATE resources
        SET file_path = regexp_replace(file_path, '^.*[\\/]', '')
        WHERE file_path ~ '[\\/]'
    """)


def downgrade() -> None:
    # Names stay valid for the old code when UPLOAD_DIR is the working directory's "uploads" folder.
    op.execute(r"""
        UPDATE resources
        SET file_path = 'uploads/' || file_path
        WHERE file_path IS NOT NULL AND file_path !~ '[\\/]'
    """)
