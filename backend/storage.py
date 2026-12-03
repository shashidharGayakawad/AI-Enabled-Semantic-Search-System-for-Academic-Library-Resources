"""Where uploaded files live.

The database stores only a file's *name*; the file itself is looked up inside UPLOAD_DIR. That keeps one
database usable from local development (UPLOAD_DIR=uploads) and from Docker (UPLOAD_DIR=/app/uploads).
Rows written by older versions hold a full path such as "uploads\\abc.pdf"; only its last part is used.
"""
import re
from pathlib import Path

from . import config


def resolve(stored: str | None) -> Path | None:
    if not stored:
        return None
    name = re.split(r"[\\/]", stored)[-1]
    return Path(config.UPLOAD_DIR) / name if name else None


def remove(stored: str | None) -> None:
    path = resolve(stored)
    if path:
        path.unlink(missing_ok=True)
