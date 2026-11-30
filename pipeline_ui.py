"""pipeline_ui.py — Gradio UI + callbacks for hiring-stage automation.

Follows the same pattern as star_rating.py + rating_callbacks.py:
  - build_stage_widget()  -> returns component handles
  - stage_status_md(stage)-> markdown status indicator
  - on_advance_slot1/2()  -> advance handler
  - on_reject_slot1/2()   -> reject handler

The widget shows the current stage under the star row, plus two buttons:
  [▶ Advance]  [✖ Reject]
"""
from __future__ import annotations

import gradio as gr

from pipeline_stages import (
    DEFAULT_STAGE, REJECTED, advance_stage, get_stage, reject_stage,
    stage_badge,
)
from rating import make_display_df


def stage_status_md(stage: str) -> str:
    """Markdown line shown under the star row."""
    return f"**Hiring Stage:** {stage_badge(stage)}"


def build_stage_widget(slot_num: int):
    """Build the per-slot stage widget.

    Returns (status_md, advance_btn, reject_btn).
    Call this right after make_star_row() for each slot.
    """
    with gr.Row(elem_classes=["stage-row"]):
        status_md = gr.Markdown(
            stage_status_md(DEFAULT_STAGE),
            elem_classes=["stage-status"],
        )
        advance_btn = gr.Button(
            "▶ Advance", size="sm", variant="primary",
            scale=0, min_width=110,
        )
        reject_btn = gr.Button(
            "✖ Reject", size="sm", variant="stop",
            scale=0, min_width=100,
        )
    return status_md, advance_btn, reject_btn


# --------------------------------------------------------------------------- #
# Callbacks
# --------------------------------------------------------------------------- #
def _rebuild_view(full_results_df, active_keywords, stages, sort_active, ratings):
    from resume_filter import filter_results_df
    from rating import sort_by_user_rating
    view = filter_results_df(full_results_df, list(active_keywords or []))
    if sort_active:
        view = sort_by_user_rating(view, ratings or {}, ascending=False)
    return view


def _stage_click_body(slot_value, stages, full_results_df,
                      active_keywords, sort_active, ratings, action):
    """Shared advance/reject body.

    Outputs: stages_state, results_output, view_state, stage_status_md
    """
    noop = (stages, gr.update(), gr.update(), gr.update())
    if not slot_value:
        return noop
    try:
        _h, pdf_path = slot_value
    except Exception:
        return noop
    if not pdf_path:
        return noop

    if action == "advance":
        new_stages = advance_stage(stages, pdf_path)
    else:
        new_stages = reject_stage(stages, pdf_path)

    new_stage = get_stage(new_stages, pdf_path)

    view = _rebuild_view(full_results_df, active_keywords, new_stages,
                         sort_active, ratings)
    return (
        new_stages,
        make_display_df(view, ratings),
        view,
        stage_status_md(new_stage),
    )


def on_advance_slot1(slot1, stages, full_results_df,
                     active_keywords, sort_active, ratings):
    return _stage_click_body(slot1, stages, full_results_df,
                             active_keywords, sort_active, ratings, "advance")


def on_advance_slot2(slot2, stages, full_results_df,
                     active_keywords, sort_active, ratings):
    return _stage_click_body(slot2, stages, full_results_df,
                             active_keywords, sort_active, ratings, "advance")


def on_reject_slot1(slot1, stages, full_results_df,
                    active_keywords, sort_active, ratings):
    return _stage_click_body(slot1, stages, full_results_df,
                             active_keywords, sort_active, ratings, "reject")


def on_reject_slot2(slot2, stages, full_results_df,
                    active_keywords, sort_active, ratings):
    return _stage_click_body(slot2, stages, full_results_df,
                             active_keywords, sort_active, ratings, "reject")


def refresh_stage_status(slot_value, stages):
    """One-output helper used when a slot is loaded/cleared."""
    if not slot_value:
        return stage_status_md(DEFAULT_STAGE)
    try:
        _h, pdf_path = slot_value
    except Exception:
        return stage_status_md(DEFAULT_STAGE)
    return stage_status_md(get_stage(stages, pdf_path))