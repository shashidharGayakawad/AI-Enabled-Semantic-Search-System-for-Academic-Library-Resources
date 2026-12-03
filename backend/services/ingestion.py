"""Text extraction, cleaning, chunking and embedding for library resources."""
import re
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from .. import embeddings, storage
from ..models import Chunk, Resource

CHUNK_WORDS = 200
CHUNK_OVERLAP_WORDS = 40


class UnreadableFileError(ValueError):
    pass


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pymupdf

        try:
            # Open from memory so no file handle is left locked (matters on Windows).
            with pymupdf.open(stream=path.read_bytes(), filetype="pdf") as doc:
                text = "\n".join(page.get_text() for page in doc)
        except Exception as exc:  # corrupt / encrypted PDFs
            raise UnreadableFileError("Could not read the PDF") from exc
    elif suffix in (".txt", ".md"):
        text = path.read_text(encoding="utf-8", errors="ignore")
    else:
        raise UnreadableFileError("Unsupported file type (use PDF or TXT)")
    text = clean_text(text)
    if not text:
        raise UnreadableFileError("No extractable text found (scanned PDF?)")
    return text


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # re-join words hyphenated across lines
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    # single newlines inside a paragraph become spaces; blank lines stay as paragraph breaks
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    text = re.sub(r"\n{2,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, size: int = CHUNK_WORDS, overlap: int = CHUNK_OVERLAP_WORDS) -> list[str]:
    """Split into overlapping windows of ~`size` words."""
    words = text.split()
    if not words:
        return []
    step = max(size - overlap, 1)
    chunks = []
    for start in range(0, len(words), step):
        chunks.append(" ".join(words[start:start + size]))
        if start + size >= len(words):
            break
    return chunks


def abstract_source(resource: Resource) -> str:
    return f"{resource.title}. {resource.abstract or ''}".strip()


def embed_abstract(resource: Resource) -> None:
    resource.abstract_embedding = embeddings.get_embedding(abstract_source(resource))


def replace_chunks(db: Session, resource: Resource, text: str) -> int:
    db.execute(delete(Chunk).where(Chunk.resource_id == resource.id))
    pieces = chunk_text(text)
    vectors = embeddings.get_embeddings(pieces)
    db.add_all(
        Chunk(resource_id=resource.id, chunk_index=i, text=piece, embedding=vec)
        for i, (piece, vec) in enumerate(zip(pieces, vectors))
    )
    return len(pieces)


def ingest_file(db: Session, resource: Resource, path: Path) -> int:
    """Extract, chunk and embed a file for a resource. Returns number of chunks."""
    text = extract_text(path)
    return replace_chunks(db, resource, text)


def reingest_stored_file(db: Session, resource: Resource) -> None:
    path = storage.resolve(resource.file_path)
    if path and path.exists():
        ingest_file(db, resource, path)
