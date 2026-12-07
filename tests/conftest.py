"""Shared fixtures for all test tiers."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest


@pytest.fixture
def sample_pdf(tmp_path):
    """A minimal valid PDF with a name, skill, and email."""
    import pymupdf as fitz
    path = tmp_path / "resume_alice.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Alice Smith\nPython developer with SQL\nalice@example.com")
    doc.save(str(path))
    doc.close()
    return str(path)


@pytest.fixture
def ten_sample_pdfs(tmp_path):
    """Ten synthetic PDFs for scale-oriented tests."""
    import pymupdf as fitz
    out = []
    for i in range(10):
        p = tmp_path / f"resume_{i:02d}.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72),
            f"Candidate {i}\nPython developer\nuser{i}@example.com")
        doc.save(str(p))
        doc.close()
        out.append(str(p))
    return out


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Redirect results_store to an isolated temp SQLite DB."""
    import results_store
    (tmp_path / "runs").mkdir()
    monkeypatch.setattr(results_store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(results_store, "DB_PATH", tmp_path / "results.db")
    monkeypatch.setattr(results_store, "RUNS_DIR", tmp_path / "runs")
    results_store._init_db()
    return tmp_path