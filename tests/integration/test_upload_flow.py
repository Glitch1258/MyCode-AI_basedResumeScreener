"""Integration: public upload page file saving."""
import os
import pytest
import upload_ui

pytestmark = pytest.mark.integration


class FakeFile:
    def __init__(self, path, orig=None):
        self.path = path
        self.orig_name = orig or os.path.basename(path)


def test_upload_pdf(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(upload_ui, "UPLOAD_DIR", str(upload_dir))

    src = tmp_path / "resume.pdf"
    src.write_bytes(b"%PDF-1.4 fake")
    msg = upload_ui._save_uploads([FakeFile(str(src))])
    assert "Uploaded 1" in msg
    assert len(list(upload_dir.glob("*.pdf"))) == 1


def test_upload_rejects_txt(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(upload_ui, "UPLOAD_DIR", str(upload_dir))

    src = tmp_path / "notes.txt"
    src.write_text("hi")
    msg = upload_ui._save_uploads([FakeFile(str(src))])
    assert "Skipped 1" in msg