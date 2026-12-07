import pandas as pd
import pytest
from results_store import save_run, load_run, list_runs, delete_run

pytestmark = pytest.mark.unit


class TestPersistence:
    def test_save_load_roundtrip(self, temp_db, sample_pdf):
        df = pd.DataFrame({
            "row_id": [0],
            "Candidate Name": ["Alice"],
            "Email": ["alice@example.com"],
            "PDF Path": [sample_pdf],
            "Initial Similarity Score": [0.9],
        })
        df.attrs["processed_texts"] = ["python"]
        df.attrs["full_keywords"] = [["python", "sql"]]

        saved = save_run("Run A", df, {}, "summary", {sample_pdf: "Screened"}, {})
        assert saved["ok"]

        loaded = load_run(saved["id"])
        assert loaded["name"] == "Run A"
        assert len(loaded["results_df"]) == 1
        assert loaded["results_df"].attrs["processed_texts"] == ["python"]
        assert loaded["results_df"].attrs["full_keywords"] == [["python", "sql"]]
        assert list(loaded["stages"].values()) == ["Screened"]

    def test_overwrite_by_name(self, temp_db, sample_pdf):
        df = pd.DataFrame({"row_id": [0], "Candidate Name": ["A"], "PDF Path": [sample_pdf]})
        df.attrs["processed_texts"] = [""]
        save_run("X", df, {}, "", {}, {})
        save_run("X", df, {}, "", {}, {})
        assert len(list_runs()) == 1

    def test_delete(self, temp_db, sample_pdf):
        df = pd.DataFrame({"row_id": [0], "Candidate Name": ["A"], "PDF Path": [sample_pdf]})
        df.attrs["processed_texts"] = [""]
        r = save_run("Del", df, {}, "", {}, {})
        delete_run(r["id"])
        assert list_runs() == []