"""Keyword-filter callbacks."""
from __future__ import annotations

import re
from typing import List

import gradio as gr

from resume_filter import (
    MAX_FILTER_KEYWORDS, clean_keywords, compute_keyword_scores, filter_results_df,
)
from ui_helpers import (
    EMPTY_PREVIEW_HTML, build_match_df, get_match_data, make_display_df, pdf_iframe_html,
)


def _split_input(raw: str) -> List[str]:
    if not raw:
        return []
    return [c.strip() for c in re.split(r"[,;]", raw) if c.strip()]


def _render_view(full_results_df, active_keywords, stages=None, role_filter="All"):
    view = filter_results_df(full_results_df, list(active_keywords or []))
    if role_filter and role_filter != "All" and stages is not None:
        if "PDF Path" in view.columns:
            mask = view["PDF Path"].astype(str).map(lambda p: stages.get(p, "Screened") == role_filter)
            view = view[mask].reset_index(drop=True)
            for k, v in full_results_df.attrs.items():
                view.attrs[k] = v
    return make_display_df(view), view


def add_keywords(current_choices, current_active, raw_input):
    new_kws = _split_input(raw_input)
    if not new_kws:
        return current_choices, gr.update(), raw_input, "Type some keywords first."
    existing_norm = {k.lower() for k in current_choices}
    truly_new = [k for k in new_kws if k.lower() not in existing_norm]
    if not truly_new:
        return current_choices, gr.update(), "", "Those keyword(s) are already in the list."
    combined = clean_keywords(list(current_choices) + truly_new)
    prev_checked = {k.lower() for k in (current_active or [])}
    new_norm = {k.lower() for k in truly_new}
    new_active = [k for k in combined
                  if k.lower() in prev_checked or k.lower() in new_norm]
    status = f"Added {len(truly_new)} keyword(s) — {len(combined)} total."
    if len(combined) >= MAX_FILTER_KEYWORDS:
        status += f" (max {MAX_FILTER_KEYWORDS})"
    return combined, gr.update(choices=combined, value=new_active), "", status


def _read_keywords_text(path: str) -> str:
    lower = str(path).lower()
    if lower.endswith(".docx"):
        import docx
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    if lower.endswith(".txt"):
        with open(str(path), "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    if lower.endswith(".pdf"):
        import pdfplumber
        parts = []
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    parts.append(t)
        return "\n".join(parts)
    raise RuntimeError("Unsupported file type — use .docx, .txt or .pdf.")


def import_keywords_from_file(file_obj, current_choices, current_active):
    if file_obj is None:
        return current_choices, gr.update(), "⚠️ No file selected."
    path = file_obj.name if hasattr(file_obj, "name") else file_obj
    try:
        text = _read_keywords_text(str(path))
    except Exception as e:
        return current_choices, gr.update(), f"❌ Could not read file: {e}"
    if not text.strip():
        return current_choices, gr.update(), "⚠️ File was empty."
    raw = re.split(r"[,;\n\r]", text)
    candidates = [k.strip() for k in raw if k.strip() and 2 <= len(k.strip()) <= 100]
    existing_norm = {k.lower() for k in current_choices}
    seen, new_kws = set(), []
    for k in candidates:
        n = k.lower()
        if n in existing_norm or n in seen:
            continue
        seen.add(n); new_kws.append(k)
    if not new_kws:
        return current_choices, gr.update(), "ℹ️ No new keywords found in the file."
    combined = clean_keywords(list(current_choices) + new_kws)
    new_lower = {k.lower() for k in combined}
    kept_active = [k for k in (current_active or []) if k.lower() in new_lower]
    return (combined, gr.update(choices=combined, value=kept_active),
            f"✅ Imported {len(new_kws)} keyword(s). They are unchecked.")


def toggle_slot_view(slot_state, current_view, full_results, keyword_choices):
    if not slot_state:
        return (gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
                gr.update(visible=False), "table",
                gr.update(value="📄 Show PDF"))
    new_view = "pdf" if current_view == "table" else "table"
    try:
        highlighted_path, original_path = slot_state[0], slot_state[1]
    except Exception:
        return (gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
                gr.update(visible=False), "table",
                gr.update(value="📄 Show PDF"))
    if new_view == "pdf":
        return (gr.update(value=pdf_iframe_html(highlighted_path, original_path),
                          visible=True),
                gr.update(visible=False), "pdf",
                gr.update(value="📊 Show Table"))
    df = build_match_df(
        get_match_data(full_results, original_path, list(keyword_choices or [])))
    return (gr.update(visible=False), gr.update(value=df, visible=True),
            "table", gr.update(value="📄 Show PDF"))


def toggle_sort_click(full_results, active_filters, keyword_choices, stages, role_filter, sort_mode, reranker_on):
    if full_results is None or getattr(full_results, "empty", True):
        return gr.update(), gr.update(), gr.update(), sort_mode, gr.update(), "⚠️ Run a screening first."

    new_sort_mode = "keyword" if sort_mode == "bert" else "bert"

    if new_sort_mode == "keyword":
        btn_label = "📊 Sort: BERT" if reranker_on else "📊 Sort: SBERT"
        if not keyword_choices:
            return gr.update(), gr.update(), gr.update(), sort_mode, gr.update(), "⚠️ Add keywords first."

        scores = compute_keyword_scores(full_results, list(keyword_choices))
        sorted_full = full_results.copy()
        for k, v in full_results.attrs.items():
            sorted_full.attrs[k] = v
        row_ids = sorted_full["row_id"].astype(int).tolist() if "row_id" in sorted_full.columns else list(range(len(sorted_full)))
        order = sorted(range(len(row_ids)), key=lambda i: scores.get(row_ids[i], 0.0), reverse=True)
    else:
        btn_label = "📊 Sort: Keyword %"
        sorted_full = full_results.copy()
        for k, v in full_results.attrs.items():
            sorted_full.attrs[k] = v
        if reranker_on and "Final Cross-Encoder Score" in sorted_full.columns:
            sorted_full["_score"] = sorted_full["Final Cross-Encoder Score"].fillna(-1)
            order = sorted_full["_score"].sort_values(ascending=False).index.tolist()
            sorted_full = sorted_full.drop(columns=["_score"])
        elif "Initial Similarity Score" in sorted_full.columns:
            order = sorted_full["Initial Similarity Score"].sort_values(ascending=False).index.tolist()
        else:
            order = list(range(len(sorted_full)))

    sorted_full = sorted_full.iloc[order].reset_index(drop=True)
    for k, v in full_results.attrs.items():
        sorted_full.attrs[k] = v

    display, view = _render_view(sorted_full, active_filters, stages, role_filter)
    return display, view, sorted_full, new_sort_mode, gr.update(value=btn_label), f"✅ Sorted by {new_sort_mode.upper()}."


def toggle_role_filter(current_role, full_results_df, active_keywords, stages):
    roles = ["All", "Screened", "Interviewing", "Offered", "Hired", "Rejected"]
    try:
        idx = roles.index(current_role)
        next_role = roles[(idx + 1) % len(roles)]
    except ValueError:
        next_role = "Screened"

    display, view = _render_view(full_results_df, active_keywords, stages, next_role)
    return next_role, gr.update(value=f"👥 Filter: {next_role}"), display, view


def on_filters_changed(full_results_df, active_keywords, stages, role_filter):
    display, view = _render_view(full_results_df, active_keywords, stages, role_filter)
    return display, view


def clear_all_filters(full_results_df, stages, role_filter):
    display, view = _render_view(full_results_df, [], stages, role_filter)
    return [], gr.update(choices=[], value=[]), "Cleared all filter keywords.", display, view