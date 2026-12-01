"""Stage-widget builder + advance/reject callbacks."""
from __future__ import annotations

import gradio as gr

from pipeline_stages import (
    DEFAULT_STAGE, advance_stage, get_stage, reject_stage, stage_badge,
)
from resume_filter import filter_results_df
from ui_helpers import make_display_df


def stage_status_md(stage: str) -> str:
    return f"**Hiring Stage:** {stage_badge(stage)}"


def build_stage_widget(slot_num: int):
    with gr.Row(elem_classes=["stage-row"]):
        status_md = gr.Markdown(stage_status_md(DEFAULT_STAGE),
                                elem_classes=["stage-status"])
        advance_btn = gr.Button("▶ Advance", size="sm", variant="primary",
                                scale=0, min_width=110)
        reject_btn = gr.Button("✖ Reject", size="sm", variant="stop",
                               scale=0, min_width=100)
    return status_md, advance_btn, reject_btn


def _stage_click_body(slot_value, stages, full_results_df, active_keywords, role_filter, action):
    noop = (stages, gr.update(), gr.update(), gr.update())
    if not slot_value:
        return noop
    try:
        _h, pdf_path = slot_value
    except Exception:
        return noop
    if not pdf_path:
        return noop
    new_stages = advance_stage(stages, pdf_path) if action == "advance" \
        else reject_stage(stages, pdf_path)
    new_stage = get_stage(new_stages, pdf_path)
    view = filter_results_df(full_results_df, list(active_keywords or []))

    if role_filter and role_filter != "All" and new_stages is not None:
        if "PDF Path" in view.columns:
            mask = view["PDF Path"].astype(str).map(lambda p: new_stages.get(p, "Screened") == role_filter)
            view = view[mask].reset_index(drop=True)
            for k, v in full_results_df.attrs.items():
                view.attrs[k] = v

    return (new_stages, make_display_df(view), view, stage_status_md(new_stage))


def on_advance_slot1(slot1, stages, full_results_df, active_keywords, role_filter):
    return _stage_click_body(slot1, stages, full_results_df, active_keywords, role_filter, "advance")


def on_advance_slot2(slot2, stages, full_results_df, active_keywords, role_filter):
    return _stage_click_body(slot2, stages, full_results_df, active_keywords, role_filter, "advance")


def on_reject_slot1(slot1, stages, full_results_df, active_keywords, role_filter):
    return _stage_click_body(slot1, stages, full_results_df, active_keywords, role_filter, "reject")


def on_reject_slot2(slot2, stages, full_results_df, active_keywords, role_filter):
    return _stage_click_body(slot2, stages, full_results_df, active_keywords, role_filter, "reject")


def refresh_stage_status(slot_value, stages):
    if not slot_value:
        return stage_status_md(DEFAULT_STAGE)
    try:
        _h, pdf_path = slot_value
    except Exception:
        return stage_status_md(DEFAULT_STAGE)
    return stage_status_md(get_stage(stages, pdf_path))