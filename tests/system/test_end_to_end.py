"""System: screen → save → load (real models, slow)."""
import pytest

pytestmark = [pytest.mark.system, pytest.mark.slow]


def test_screen_save_load(sample_pdf, temp_db):
    from resume_screener import ResumeScreeningSystem
    from results_store import save_run, load_run

    system = ResumeScreeningSystem(top_n=5)
    df = system.screen_resumes([sample_pdf], "Python developer", use_reranker=False)
    assert not df.empty

    stages = {pdf: "Screened" for pdf in df["PDF Path"]}
    saved = save_run("E2E", df, {}, "test", stages, {})
    assert saved["ok"]

    loaded = load_run(saved["id"])
    assert len(loaded["results_df"]) == len(df)
    assert list(loaded["stages"].values()) == ["Screened"] * len(df)