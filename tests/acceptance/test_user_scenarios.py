"""Acceptance: SRS scenarios AC-1 … AC-10."""
import datetime
import pandas as pd
import pytest
import upload_ui
from mass_email import build_gcal_url, build_gmail_url

pytestmark = pytest.mark.acceptance


class TestAC1ScreenAndSelect:
    @pytest.mark.slow
    def test_screen_and_pick_top3(self, ten_sample_pdfs, temp_db):
        from resume_screener import ResumeScreeningSystem
        df = ResumeScreeningSystem(top_n=10).screen_resumes(
            ten_sample_pdfs, "Python developer", use_reranker=False,
        )
        assert len(df) == 10
        assert len(df.head(3)) == 3


class TestAC2Persistence:
    def test_save_and_reload(self, temp_db, sample_pdf):
        from results_store import save_run, load_run
        df = pd.DataFrame({
            "row_id": [0], "Candidate Name": ["A"],
            "PDF Path": [sample_pdf], "Initial Similarity Score": [0.9],
        })
        df.attrs["processed_texts"] = ["python"]
        r = save_run("AC2", df, {}, "", {sample_pdf: "Screened"}, {})
        loaded = load_run(r["id"])
        assert list(loaded["stages"].values()) == ["Screened"]


class TestAC5CandidateUpload:
    def test_candidate_upload(self, tmp_path, monkeypatch):
        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        monkeypatch.setattr(upload_ui, "UPLOAD_DIR", str(upload_dir))
        src = tmp_path / "r.pdf"
        src.write_bytes(b"%PDF")

        class F:
            path = str(src)
            orig_name = "r.pdf"

        assert "Uploaded" in upload_ui._save_uploads([F()])


class TestAC6StaggeredCalendar:
    def test_three_links_three_times(self):
        start = datetime.datetime(2026, 1, 15, 9, 0)
        links = []
        for i in range(3):
            s = start + datetime.timedelta(minutes=30 * i)
            e = s + datetime.timedelta(minutes=30)
            links.append(build_gcal_url(f"Int {i}", s, e))
        assert len(set(links)) == 3


class TestAC7Gmail:
    def test_bcc_url(self):
        url = build_gmail_url(["a@b.co", "c@d.co"])
        assert "bcc=" in url


class TestAC8InvalidDate:
    def test_invalid(self):
        from app import _parse_datetime_safe
        with pytest.raises(ValueError):
            _parse_datetime_safe("2026", "02", "30", "09", "00")


class TestAC9EmailExtraction:
    def test_obfuscated(self):
        from email_extractor import find_emails
        assert find_emails("me [at] corp [dot] com") == ["me@corp.com"]


class TestAC10UploadRejectsTxt:
    def test_reject(self, tmp_path, monkeypatch):
        upload_dir = tmp_path / "uploads"
        upload_dir.mkdir()
        monkeypatch.setattr(upload_ui, "UPLOAD_DIR", str(upload_dir))
        p = tmp_path / "x.txt"
        p.write_text("hi")

        class F:
            path = str(p)
            orig_name = "x.txt"

        assert "Skipped" in upload_ui._save_uploads([F()])