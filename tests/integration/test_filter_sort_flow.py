"""Integration: filter → sort → advance stage (no Gradio launch)."""
import pandas as pd
import pytest
from filter_callbacks import toggle_sort_click
from pipeline_ui import on_advance_slot1
from pipeline_stages import initialize_stages

pytestmark = pytest.mark.integration


@pytest.fixture
def results_df():
    df = pd.DataFrame({
        "row_id": [0, 1],
        "Candidate Name": ["Alice", "Bob"],
        "PDF Path": ["/a", "/b"],
        "Initial Similarity Score": [0.9, 0.7],
        "Final Cross-Encoder Score": [0.8, 0.6],
    })
    df.attrs["processed_texts"] = ["python sql", "java"]
    df.attrs["full_keywords"] = [["python"], ["java"]]
    return df


def test_sort_by_keyword_promotes_full_match(results_df):
    stages = initialize_stages(results_df)
    display, view, full, mode, _, _ = toggle_sort_click(
        results_df, [], ["python", "sql"], stages, "All", "bert", True,
    )
    assert mode == "keyword"
    assert view.iloc[0]["Candidate Name"] == "Alice"


def test_advance_stage_changes_pipeline(results_df):
    stages = initialize_stages(results_df)
    slot = (None, "/a")  # (highlighted, original)
    new_stages, _, _, md = on_advance_slot1(slot, stages, results_df, [], "All")
    assert new_stages["/a"] == "Interviewing"
    assert "Interviewing" in md