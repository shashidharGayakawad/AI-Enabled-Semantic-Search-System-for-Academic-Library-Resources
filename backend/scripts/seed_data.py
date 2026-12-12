"""Load the demo library (data/seed.json) into the database.

Run from the project root:  python -m backend.scripts.seed_data

- Idempotent: resources whose SAMPLE-xxxx identifier already exists are skipped.
- Entries with a "body" get a generated PDF (saved in data/pdfs/) that is attached,
  chunked and embedded, so full-text/RAG features can be demonstrated.
"""
import json
import shutil
import uuid
from pathlib import Path

import pymupdf
from sqlalchemy import select

from backend import config
from backend.database import SessionLocal
from backend.models import Resource, ResourceType
from backend.services import ingestion

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


def make_pdf(path: Path, title: str, authors: list[str], body: str) -> None:
    rect = pymupdf.Rect(60, 60, 535, 780)
    scratch = pymupdf.open()
    probe = scratch.new_page()

    def fits(words: list[str]) -> bool:
        # insert_textbox returns a negative number when the text does not fit in the rectangle
        return probe.insert_textbox(rect, " ".join(words), fontsize=11) >= 0

    remaining = f"{title}\n{', '.join(authors)}\n\n{body}".split(" ")
    pages: list[str] = []
    while remaining:
        lo, hi = 1, len(remaining)
        while lo < hi:  # largest prefix of words that fits on one page
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if fits(remaining[:mid]) else (lo, mid - 1)
        pages.append(" ".join(remaining[:lo]))
        remaining = remaining[lo:]
    scratch.close()

    doc = pymupdf.open()
    for text in pages:
        doc.new_page().insert_textbox(rect, text, fontsize=11)
    doc.save(path)
    doc.close()


def main() -> None:
    entries = json.loads((DATA_DIR / "seed.json").read_text(encoding="utf-8"))
    pdf_dir = DATA_DIR / "pdfs"
    pdf_dir.mkdir(exist_ok=True)
    upload_dir = Path(config.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    created = skipped = 0
    with SessionLocal() as db:
        for i, entry in enumerate(entries, start=1):
            identifier = f"SAMPLE-{i:04d}"
            if db.scalar(select(Resource.id).where(Resource.identifier == identifier)):
                skipped += 1
                continue
            body = entry.get("body")
            if entry.get("body_file"):
                body = (DATA_DIR / "docs" / entry["body_file"]).read_text(encoding="utf-8")
            resource = Resource(
                title=entry["title"], authors=entry["authors"], abstract=entry["abstract"],
                year=entry["year"], subject=entry["subject"], type=ResourceType(entry["type"]),
                identifier=identifier, department=entry["department"],
                total_copies=entry.get("copies", 3 if entry["type"] == "book" else 1),
            )
            ingestion.embed_abstract(resource)
            db.add(resource)
            db.flush()
            if body:
                pdf_path = pdf_dir / f"{identifier}.pdf"
                make_pdf(pdf_path, entry["title"], entry["authors"], body)
                stored = upload_dir / f"{uuid.uuid4().hex}.pdf"
                shutil.copyfile(pdf_path, stored)
                n = ingestion.ingest_file(db, resource, stored)
                resource.file_path = stored.name  # name only; resolved inside UPLOAD_DIR
                print(f"  {identifier}: attached PDF, {n} chunk(s)")
            created += 1
        db.commit()
    print(f"Seed complete: {created} created, {skipped} already present")


if __name__ == "__main__":
    main()
