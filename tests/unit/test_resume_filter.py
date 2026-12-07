import pandas as pd
import pytest
from resume_filter import (
    clean_keywords, matches_processed_text, filter_results_df,
    keyword_match_percentage, compute_keyword_scores, MAX_FILTER_KEYWORDS,
)

pytestmark = pytest.mark.unit


class TestCleanKeywords:
    def test_basic(self):
        assert clean_keywords(["Python", "SQL"]) == ["Python", "SQL"]

    def test_dedup_case_insensitive(self):
        assert clean_keywords(["python", "PYTHON"]) == ["python"]

    def test_drop_short(self):
        assert clean_keywords(["a", "ok"]) == ["ok"]

    def test_cap(self):
        kws = [f"k{i}" for i in range(50)]
        assert len(clean_keywords(kws)) == MAX_FILTER_KEYWORDS


class TestMatching:
    def test_simple(self):
        assert matches_processed_text("python developer", "python")

    def test_phrase(self):
        assert matches_processed_text("machine learning expert", "machine learning")

    def test_word_boundary(self):
        assert not matches_processed_text("start program", "art")

    def test_case_insensitive(self):
        assert matches_processed_text("PYTHON DEV", "python")

    def test_empty(self):
        assert not matches_processed_text("", "python")


def _make_df():
    df = pd.DataFrame({
        "row_id": [0, 1, 2],
        "Candidate Name": ["A", "B", "C"],
        "PDF Path": ["/a", "/b", "/c"],
    })
    df.attrs["processed_texts"] = ["python sql", "java spring", "python django sql"]
    return df


class TestFilterResults:
    def test_match_all(self):
        r = filter_results_df(_make_df(), ["python", "sql"])
        assert list(r["Candidate Name"]) == ["A", "C"]

    def test_no_keywords_returns_all(self):
        assert len(filter_results_df(_make_df(), [])) == 3

    def test_preserves_attrs(self):
        df = _make_df()
        r = filter_results_df(df, ["python"])
        assert "processed_texts" in r.attrs


class TestScoring:
    def test_percentage(self):
        assert keyword_match_percentage("python sql", ["python", "sql"]) == 100.0
        assert keyword_match_percentage("python only", ["python", "sql"]) == 50.0

    def test_scores(self):
        scores = compute_keyword_scores(_make_df(), ["python", "sql"])
        assert scores[0] == 100.0
        assert scores[1] == 0.0
        assert scores[2] == 100.0