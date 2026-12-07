import datetime
import pandas as pd
import pytest
from mass_email import (
    build_gmail_url, build_mailto_url, chunk_recipients,
    build_gcal_url, get_emails_by_stage,
)

pytestmark = pytest.mark.unit


class TestGmail:
    def test_url(self):
        url = build_gmail_url(["a@b.co"], subject="Hi")
        assert "mail.google.com" in url
        assert "bcc=a%40b.co" in url
        assert "su=Hi" in url

    def test_empty(self):
        assert build_gmail_url([]) == ""


class TestMailto:
    def test_url(self):
        url = build_mailto_url(["a@b.co"])
        assert url.startswith("mailto:?")
        assert "bcc=" in url


class TestChunk:
    def test_split(self):
        emails = [f"u{i}@x.co" for i in range(60)]
        chunks = chunk_recipients(emails, max_per_chunk=25)
        assert [len(c) for c in chunks] == [25, 25, 10]


class TestGcal:
    def test_url(self):
        s = datetime.datetime(2026, 1, 15, 9, 0)
        e = datetime.datetime(2026, 1, 15, 9, 30)
        url = build_gcal_url("Interview", s, e, email="a@b.co")
        assert "calendar.google.com" in url
        assert "20260115T090000" in url
        assert "add=a%40b.co" in url


class TestByStage:
    def test_filters_and_dedups(self):
        df = pd.DataFrame({
            "PDF Path": ["/a", "/b", "/c"],
            "Email": ["x@y.co", "x@y.co", "z@w.co"],
        })
        stages = {"/a": "Screened", "/b": "Interviewing", "/c": "Screened"}
        assert get_emails_by_stage(df, stages, "Screened") == ["x@y.co", "z@w.co"]