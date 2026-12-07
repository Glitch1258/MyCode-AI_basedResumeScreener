"""Integration: resume screener across extraction → embedding → DataFrame."""
import pytest

pytestmark = [pytest.mark.integration, pytest.mark.slow]


class TestScreening:
    def test_sbert_only(self, sample_pdf):
        from resume_screener import ResumeScreeningSystem
        system = ResumeScreeningSystem(top_n=10)
        df = system.screen_resumes([sample_pdf], "Python developer", use_reranker=False)
        assert not df.empty
        for col in ("row_id", "Candidate Name", "Email", "PDF Path"):
            assert col in df.columns
        assert df.attrs["processed_texts"]
        assert df.attrs["full_keywords"]

    def test_reranker_on(self, sample_pdf):
        from resume_screener import ResumeScreeningSystem
        system = ResumeScreeningSystem(top_n=10)
        df = system.screen_resumes([sample_pdf], "Python developer", use_reranker=True)
        assert "Final Cross-Encoder Score" in df.columns