from pathlib import Path

import pytest

from backend import config, storage


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize("stored", [
    "abc.pdf",                      # current format: name only
    "uploads\\abc.pdf",             # written by older code on Windows
    "uploads/abc.pdf",              # older code, POSIX style
    "/app/uploads/abc.pdf",         # older code inside Docker
    "C:\\Users\\x\\uploads\\abc.pdf",
])
def test_any_stored_form_resolves_inside_upload_dir(stored, upload_dir):
    assert storage.resolve(stored) == Path(upload_dir) / "abc.pdf"


@pytest.mark.parametrize("stored", [None, "", "uploads/"])
def test_missing_values_resolve_to_none(stored):
    assert storage.resolve(stored) is None


def test_remove_deletes_the_file_and_tolerates_missing_ones(upload_dir):
    f = Path(upload_dir) / "x.pdf"
    f.write_bytes(b"%PDF")
    storage.remove("uploads\\x.pdf")
    assert not f.exists()
    storage.remove("x.pdf")      # already gone: no error
    storage.remove(None)
