"""Save/load dialog callbacks."""
from __future__ import annotations

import logging
from datetime import datetime

import gradio as gr

from callbacks import save_results as save_results_csv
from pipeline_stages import DEFAULT_STAGE
from pipeline_ui import stage_status_md
from results_store import delete_run, list_runs, load_run, save_run
from ui_helpers import EMPTY_PREVIEW_HTML, empty_match_df, make_display_df

logger = logging.getLogger(__name__)


def _runs_to_choices(runs):
    return [(f"{r['name']}  —  {r['created_at']}  ({r['n_candidates']} candidates)", r["id"])
            for r in runs]


def open_save_dialog(full_results_df):
    default = f"Screening {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    warn = ""
    if full_results_df is None or getattr(full_results_df, "empty", True):
        warn = "⚠️ No results to save — run a screening first."
    return gr.update(visible=True), gr.update(value=default), warn


def cancel_save_dialog():
    return gr.update(visible=False), ""


def save_to_db(name, full_results_df, summary, stages):
    if full_results_df is None or getattr(full_results_df, "empty", True):
        return gr.update(), "⚠️ Nothing to save.", gr.update()
    result = save_run(name, full_results_df, {}, summary or "", stages or {}, {})
    if result["ok"]:
        return gr.update(visible=False), "", gr.update(value="")
    return gr.update(), f"❌ {result['message']}", gr.update()


def save_csv_only(full_results_df):
    return f"📄 {save_results_csv(full_results_df)}"


def open_load_dialog():
    runs = list_runs()
    if not runs:
        return (gr.update(visible=True), gr.update(choices=[], value=None),
                "No saved runs yet.")
    return (gr.update(visible=True),
            gr.update(choices=_runs_to_choices(runs), value=None), "")


def cancel_load_dialog():
    return gr.update(visible=False), ""


def delete_selected_run(run_id):
    if not run_id:
        return gr.update(), "⚠️ Select a run first."
    result = delete_run(int(run_id))
    runs = list_runs()
    status = ("🗑 " if result["ok"] else "❌ ") + result["message"]
    return gr.update(choices=_runs_to_choices(runs), value=None), status


def _load_unchanged(msg=""):
    """29 no-op outputs."""
    return (
        gr.update(), gr.update(), gr.update(),
        gr.update(), gr.update(), gr.update(),
        gr.update(), gr.update(), gr.update(),
        gr.update(), gr.update(), gr.update(),
        gr.update(), gr.update(), gr.update(),
        gr.update(), gr.update(),
        gr.update(), gr.update(),
        gr.update(),
        gr.update(), gr.update(),
        gr.update(), gr.update(), gr.update(), gr.update(), gr.update(),
        gr.update(), msg,
    )


def load_selected_run(run_id):
    """29 outputs."""
    if not run_id:
        return _load_unchanged("⚠️ Select a run first.")
    data = load_run(int(run_id))
    if data is None:
        return _load_unchanged("❌ Could not load that run.")
    df = data["results_df"]
    stages = data.get("stages") or {}
    summary = data["summary"] or ""

    reranker_on = "Final Cross-Encoder Score" in df.columns and not df["Final Cross-Encoder Score"].isna().all()
    sort_btn_label = "📊 Sort: Keyword %" if reranker_on else "📊 Sort: SBERT"

    return (
        make_display_df(df),
        df,
        df.copy(),
        gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
        gr.update(value=empty_match_df(), visible=False),
        None,
        gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
        gr.update(value=empty_match_df(), visible=False),
        None,
        1,
        "table", "table",
        gr.update(value="📄 Show PDF"),
        gr.update(value="📄 Show PDF"),
        summary,
        "### Preview Slot 1", "### Preview Slot 2",
        [], gr.update(choices=[], value=[]),
        stages,
        stage_status_md(DEFAULT_STAGE),
        stage_status_md(DEFAULT_STAGE),
        reranker_on,
        "All",
        "bert",
        gr.update(value="👥 Filter: All"),
        gr.update(value=sort_btn_label),
        gr.update(visible=False),
        f"✅ Loaded '{data['name']}' ({len(df)} candidates).",
    )