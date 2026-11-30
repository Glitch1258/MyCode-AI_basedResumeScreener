"""email_ui.py — Mass-email modal dialog and callbacks.

Pattern mirrors results_ui.py + results_callbacks.py:
  build_email_dialog()  -> component handles
  open_email_dialog()   -> populate summary + defaults
  send_emails_click()   -> run campaign, return status
"""
from __future__ import annotations

import logging
from typing import List

import gradio as gr

from email_sender import (
    EmailCampaign, PLACEHOLDER_EMAIL, recipients_from_df,
    send_campaign, smtp_configured,
)
from pipeline_stages import ALL_STAGES

logger = logging.getLogger(__name__)


def build_email_dialog():
    """Return all handles used by the callbacks and app.py wiring.

    Returns dict of components.
    """
    with gr.Column(visible=False, elem_classes=["modal-overlay", "email-modal"]) as dialog:
        with gr.Column(elem_classes=["modal-box", "email-modal-box"]):
            gr.Markdown("### 📨 Send Mass Emails")

            with gr.Row():
                min_rating = gr.Slider(
                    minimum=1, maximum=10, value=1, step=1,
                    label="Minimum ★ rating",
                )
                max_rating = gr.Slider(
                    minimum=1, maximum=10, value=10, step=1,
                    label="Maximum ★ rating",
                )

            stages_cb = gr.CheckboxGroup(
                choices=ALL_STAGES,
                value=["Screened", "Interviewing", "Offered", "Hired"],
                label="Include candidates in these hiring stages",
            )

            subject = gr.Textbox(
                label="Subject",
                placeholder="e.g. Interview invitation — Senior Python Dev",
                lines=1,
            )
            body = gr.Textbox(
                label="Body (plain text)",
                placeholder="Hi {name},\n\nWe'd like to invite you…",
                lines=8,
            )
            dry_run = gr.Checkbox(
                label="Dry run (don't actually send — just report)",
                value=True,
            )
            skip_placeholder = gr.Checkbox(
                label=f"Skip placeholder addresses ({PLACEHOLDER_EMAIL})",
                value=True,
            )

            audience_md = gr.Markdown("Audience: —")
            refresh_btn = gr.Button("🔄 Refresh audience preview",
                                    variant="secondary", size="sm")

            with gr.Row():
                send_btn = gr.Button("📤 Send", variant="primary", scale=2)
                cancel_btn = gr.Button("Cancel", variant="stop", scale=1)

            status_md = gr.Markdown("")

    return {
        "dialog": dialog,
        "min_rating": min_rating,
        "max_rating": max_rating,
        "stages_cb": stages_cb,
        "subject": subject,
        "body": body,
        "dry_run": dry_run,
        "skip_placeholder": skip_placeholder,
        "audience_md": audience_md,
        "refresh_btn": refresh_btn,
        "send_btn": send_btn,
        "cancel_btn": cancel_btn,
        "status_md": status_md,
    }


# --------------------------------------------------------------------------- #
# Callbacks
# --------------------------------------------------------------------------- #
def _audience_preview(full_results_df, ratings, stages,
                      min_r, max_r, stages_list) -> str:
    recipients = recipients_from_df(
        full_results_df, ratings or {}, stages or {},
        min_rating=int(min_r), max_rating=int(max_r),
        stages_in=stages_list, require_stages=bool(stages_list),
    )
    n = len(recipients)
    placeholders = sum(1 for e in recipients if e == PLACEHOLDER_EMAIL)
    real = n - placeholders
    configured = "✅ SMTP configured" if smtp_configured() else "⚠️ SMTP not configured (dry-run only)"
    head = ", ".join(recipients[:5]) + ("…" if n > 5 else "")
    lines = [
        f"**Audience:** {n} recipient(s) — {real} real, {placeholders} placeholder",
        f"**SMTP:** {configured}",
    ]
    if n:
        lines.append(f"First few: `{head}`")
    return "\n\n".join(lines)


def open_email_dialog(full_results_df, ratings, stages):
    """Outputs: dialog, audience_md, status_md, subject, body, dry_run."""
    audience = _audience_preview(
        full_results_df, ratings, stages, 1, 10,
        ["Screened", "Interviewing", "Offered", "Hired"],
    )
    warning = ""
    if full_results_df is None or getattr(full_results_df, "empty", True):
        warning = "⚠️ No screening results loaded yet."
    return (
        gr.update(visible=True),
        audience,
        warning,
        gr.update(value=""),
        gr.update(value=""),
        gr.update(value=True),
    )


def cancel_email_dialog():
    return gr.update(visible=False), ""


def refresh_audience(full_results_df, ratings, stages,
                     min_r, max_r, stages_list):
    return _audience_preview(full_results_df, ratings, stages,
                             min_r, max_r, stages_list)


def send_emails_click(full_results_df, ratings, stages,
                      min_r, max_r, stages_list,
                      subject, body, dry_run, skip_placeholder):
    """Outputs: dialog, status_md."""
    if full_results_df is None or getattr(full_results_df, "empty", True):
        return gr.update(), "⚠️ No results to email."

    if not subject or not subject.strip():
        return gr.update(), "⚠️ Please enter a subject."
    if not body or not body.strip():
        return gr.update(), "⚠️ Please enter a body."

    recipients = recipients_from_df(
        full_results_df, ratings or {}, stages or {},
        min_rating=int(min_r), max_rating=int(max_r),
        stages_in=stages_list or [], require_stages=bool(stages_list),
    )
    if not recipients:
        return gr.update(), "⚠️ No candidates match the current filters."

    campaign = EmailCampaign(
        subject=subject.strip(),
        body=body,
        to_emails=recipients,
        dry_run=bool(dry_run),
    )
    try:
        result = send_campaign(campaign, skip_placeholder=bool(skip_placeholder))
    except Exception as e:
        logger.exception("Mass email failed")
        return gr.update(), f"❌ Send failed: {e}"

    # Keep the dialog open if it was a dry run (so the user can flip it off);
    # close on a real send.
    keep_open = bool(dry_run)
    return (
        gr.update(visible=keep_open),
        result.summary(),
    )