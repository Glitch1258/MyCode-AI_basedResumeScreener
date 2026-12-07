"""Integration: real DataFrame → SQLite → back."""
import pandas as pd
import pytest
from results_store import save_run, load_run

pytestmark = pytest.mark.integration


def test_roundtrip_preserves_everything(temp_db, sample_pdf):
    df = pd.DataFrame({
        "row_id": [0],
        "Candidate Name": ["Alice"],
        "PDF Path": [sample_pdf],
        "Initial Similarity Score": [0.8],
        "Final Cross-Encoder Score": [0.7],
    })
    df.attrs["processed_texts"] = ["python sql"]
    df.attrs["full_keywords"] = [["python", "sql"]]

    stages = {sample_pdf: "Interviewing"}
    saved = save_run("RT", df, {}, "sum", stages, {})
    assert saved["ok"]

    loaded = load_run(saved["id"])
    assert loaded["results_df"].attrs["processed_texts"] == ["python sql"]
    assert loaded["results_df"].attrs["full_keywords"] == [["python", "sql"]]
    assert list(loaded["stages"].values()) == ["Interviewing"]