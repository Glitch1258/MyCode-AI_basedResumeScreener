"""HTML + DataFrame helpers for the Gradio UI."""
import html as _html
import os
from urllib.parse import quote

import pandas as pd

from resume_filter import matches_processed_text

EMPTY_PREVIEW_HTML = (
    "<div style='display:flex;align-items:center;justify-content:center;"
    "height:100%;min-height:600px;border:2px dashed #bbb;border-radius:8px;"
    "color:#888;font-size:14px;'>Empty slot — click a candidate to preview</div>"
)


def _esc(s) -> str:
    """Escape a string for safe HTML / Markdown-that-renders-HTML output."""
    return _html.escape(str(s if s is not None else ""), quote=True)


def make_display_df(view_df) -> pd.DataFrame:
    """Single-column display table used by the candidates list."""
    if view_df is None or getattr(view_df, "empty", True):
        return pd.DataFrame(columns=["Candidate Name"])
    if "Candidate Name" not in view_df.columns:
        return pd.DataFrame(columns=["Candidate Name"])
    return view_df[["Candidate Name"]].copy()


def empty_match_df() -> pd.DataFrame:
    return pd.DataFrame(columns=["Found", "Keyword"])


def pdf_iframe_html(highlighted_path: str, original_path: str, height: int = 620) -> str:
    # URL-encode the path so filenames with spaces, '#', '?', '&', '%',
    # non-ASCII characters, etc. still resolve correctly.
    safe_path = quote(str(highlighted_path), safe="/")
    url = f"/gradio_api/file={safe_path}"
    return (
        f"<div style='width:100%;height:{height}px;'>"
        f"<iframe src='{url}' style='width:100%;height:100%;border:1px solid #ddd;"
        f"border-radius:6px;' title='Highlighted PDF'></iframe></div>"
        f"<p style='margin-top:6px;'><a href='{url}' target='_blank' "
        f"rel='noopener'>Open in new tab ↗</a></p>"
    )


def slot_from_state(slot, slot_num: int):
    if not slot:
        return EMPTY_PREVIEW_HTML, f"### Preview Slot {slot_num}"
    try:
        highlighted, original = slot[0], slot[1]
    except Exception:
        return EMPTY_PREVIEW_HTML, f"### Preview Slot {slot_num}"
    return pdf_iframe_html(highlighted, original), \
           f"### Preview Slot {slot_num}: {_esc(os.path.basename(original))}"


def slot_title(slot, slot_num: int) -> str:
    if not slot:
        return f"### Preview Slot {slot_num}"
    try:
        # Filename comes from an untrusted upload — escape before rendering.
        return f"### Preview Slot {slot_num}: {_esc(os.path.basename(slot[1]))}"
    except Exception:
        return f"### Preview Slot {slot_num}"


def get_match_data(full_results_df, pdf_path, keywords):
    kws = list(keywords or [])
    if not kws:
        return []
    if full_results_df is None or getattr(full_results_df, "empty", True):
        return [(kw, False) for kw in kws]
    if "PDF Path" not in full_results_df.columns:
        return [(kw, False) for kw in kws]
    match = full_results_df[full_results_df["PDF Path"].astype(str) == str(pdf_path)]
    if match.empty:
        return [(kw, False) for kw in kws]
    try:
        row_id = int(match.iloc[0]["row_id"])
    except Exception:
        return [(kw, False) for kw in kws]
    pts = full_results_df.attrs.get("processed_texts", [])
    text = pts[row_id] if 0 <= row_id < len(pts) else ""
    return [(kw, matches_processed_text(text, kw)) for kw in kws]


def build_match_df(matches) -> pd.DataFrame:
    if not matches:
        return empty_match_df()
    return pd.DataFrame(
        [{"Found": "✅" if f else "❌", "Keyword": str(kw)} for kw, f in matches],
        columns=["Found", "Keyword"],
    )