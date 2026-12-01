"""Main Gradio event handlers."""
import logging
import os
import shutil
from datetime import datetime

import gradio as gr
import pandas as pd

from pdf_viewer import highlight_keywords_in_pdf
from pipeline_stages import DEFAULT_STAGE, get_stage, initialize_stages
from pipeline_ui import stage_status_md
from resume_screener import ResumeScreeningSystem
from ui_helpers import (
    EMPTY_PREVIEW_HTML, build_match_df, get_match_data, make_display_df, slot_title,
)

logger = logging.getLogger(__name__)


def _path(f):
    return f.name if hasattr(f, "name") else f


def _empty_results(msg, stages=None):
    """27 outputs matching process_resumes."""
    return (
        pd.DataFrame(columns=["Candidate Name"]),
        None, None,
        gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
        gr.update(visible=False), None,
        gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
        gr.update(visible=False), None,
        1, "table", "table",
        gr.update(value="📄 Show PDF"), gr.update(value="📄 Show PDF"),
        msg,
        "### Preview Slot 1", "### Preview Slot 2",
        [], gr.update(choices=[], value=[]),
        stages or {},
        stage_status_md(DEFAULT_STAGE),
        stage_status_md(DEFAULT_STAGE),
        True,
        "All",
        "bert",
        gr.update(value="👥 Filter: All"),
        gr.update(value="📊 Sort: Keyword %"),
    )


def process_resumes(resume_dir, jd_file, top_n, use_reranker, progress=gr.Progress()):
    if not resume_dir or not jd_file:
        return _empty_results("⚠️ Please select a resume folder and a job description file.")
    try:
        progress(0.0, desc="Initializing...")
        system = ResumeScreeningSystem(top_n=int(top_n))

        progress(0.1, desc="Reading JD...")
        job_description = system.extract_text_from_file(_path(jd_file))
        if not job_description:
            return _empty_results("❌ Could not extract text from job description.")

        items = resume_dir if isinstance(resume_dir, list) else [resume_dir]
        paths = [_path(f) for f in items
                 if str(_path(f)).lower().endswith((".pdf", ".docx"))]
        if not paths:
            return _empty_results("⚠️ No PDF/DOCX files found.")

        progress(0.2, desc=f"Processing {len(paths)} resumes...")
        results_df = system.screen_resumes(
            paths, job_description, use_reranker=bool(use_reranker))

        progress(0.9, desc="Summarizing...")
        top_name = results_df.iloc[0]['Candidate Name'] if not results_df.empty else 'N/A'
        if use_reranker and not results_df.empty:
            top_score = f"{results_df.iloc[0]['Final Cross-Encoder Score']:.3f}"
        else:
            top_score = (f"{results_df.iloc[0]['Initial Similarity Score']:.3f} (SBERT only)"
                         if not results_df.empty else 'N/A')

        summary = (
            f"## ✅ Screening Complete\n"
            f"- Files: {len(paths)}\n"
            f"- Total candidates: {len(results_df)}\n"
            f"- Top candidate: {top_name}\n"
            f"- Top score: {top_score}\n\n"
            f"### Model\n"
            f"- SBERT: all-MiniLM-L6-v2\n"
            f"- Cross-Encoder: cross-encoder/ms-marco-MiniLM-L-6-v2\n"
            f"- Reranker: {'ON' if use_reranker else 'OFF'}\n"
            f"- Top N: {system.top_n}\n\n"
            f"### Tip\n"
            f"Click a candidate to load. Slots show keyword table; toggle to PDF.\n"
            f"Use **📊 Sort by Keyword %** to rank by keyword coverage."
        )

        progress(1.0, desc="Complete!")
        stages = initialize_stages(results_df)
        display_df = make_display_df(results_df)

        return (
            display_df, results_df, results_df.copy(),
            gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
            gr.update(visible=False), None,
            gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
            gr.update(visible=False), None,
            1, "table", "table",
            gr.update(value="📄 Show PDF"), gr.update(value="📄 Show PDF"),
            summary,
            "### Preview Slot 1", "### Preview Slot 2",
            [], gr.update(choices=[], value=[]),
            stages,
            stage_status_md(DEFAULT_STAGE),
            stage_status_md(DEFAULT_STAGE),
            bool(use_reranker),
            "All",
            "bert",
            gr.update(value="👥 Filter: All"),
            gr.update(value="📊 Sort: Keyword %") if use_reranker else gr.update(value="📊 Sort: SBERT")
        )
    except Exception as e:
        logger.error(f"Error: {e}")
        return _empty_results(f"❌ Error: {str(e)}")


def save_results(full_results_df):
    if full_results_df is None or full_results_df.empty:
        return "No results to save."
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"resume_screening_results_{timestamp}.csv"
    full_results_df.drop(columns=["row_id"], errors="ignore").to_csv(filename, index=False)
    return f"Results saved to {filename}"


def on_row_select(view_df, slot1, slot2, active_slot,
                  slot1_view_mode, slot2_view_mode,
                  stages, keyword_choices,
                  evt: gr.SelectData):
    """16 outputs."""
    def _unchanged(msg=""):
        return (gr.update(), gr.update(), slot1,
                gr.update(), gr.update(), slot2,
                active_slot, slot1_view_mode, slot2_view_mode,
                gr.update(), gr.update(),
                msg, gr.update(), gr.update(),
                gr.update(), gr.update())

    if view_df is None or getattr(view_df, "empty", True):
        return _unchanged("")
    if slot1 is not None and slot2 is not None:
        return _unchanged("⚠️ Both slots full. Clear one to load another.")
    try:
        row = int(evt.index[0]) if isinstance(evt.index, (list, tuple)) else int(evt.index)
    except Exception:
        return _unchanged("")
    if row < 0 or row >= len(view_df):
        return _unchanged("")

    row_data = view_df.iloc[row]
    pdf_path = row_data.get("PDF Path")
    candidate_name = row_data.get("Candidate Name")
    try:
        row_id = int(row_data["row_id"])
    except (KeyError, ValueError, TypeError):
        row_id = row

    keywords = []
    try:
        full_kw_lists = view_df.attrs.get("full_keywords")
        if full_kw_lists is not None and 0 <= row_id < len(full_kw_lists):
            keywords = list(full_kw_lists[row_id])
    except Exception:
        pass
    if not keywords:
        raw = row_data.get("Extracted Keywords", "") or ""
        keywords = ([str(k) for k in raw] if isinstance(raw, (list, tuple))
                    else [k.strip() for k in str(raw).split(",") if k.strip()])

    if not pdf_path:
        return _unchanged("No PDF path for this candidate.")

    try:
        highlighted_path = highlight_keywords_in_pdf(pdf_path, keywords)
    except Exception as e:
        logger.error(f"Highlight failed: {e}")
        highlighted_path = pdf_path

    local_preview = os.path.join(os.getcwd(), os.path.basename(highlighted_path))
    try:
        shutil.copyfile(highlighted_path, local_preview)
    except Exception:
        local_preview = highlighted_path

    new_slot_value = (local_preview, pdf_path)
    all_kw = list(keyword_choices or [])

    if slot1 is None:
        target_slot = 1
        new_s1, new_s2 = new_slot_value, slot2
        new_slot1_view, new_slot2_view = "table", slot2_view_mode
        new_active = 2 if slot2 is None else 1
        df1 = build_match_df(get_match_data(view_df, pdf_path, all_kw))
        html1, table1 = gr.update(visible=False), gr.update(value=df1, visible=True)
        html2, table2 = gr.update(), gr.update()
        title1, title2 = slot_title(new_s1, 1), gr.update()
        btn1, btn2 = gr.update(value="📄 Show PDF"), gr.update()
    else:
        target_slot = 2
        new_s1, new_s2 = slot1, new_slot_value
        new_slot1_view, new_slot2_view = slot1_view_mode, "table"
        new_active = 2
        df2 = build_match_df(get_match_data(view_df, pdf_path, all_kw))
        html1, table1 = gr.update(), gr.update()
        html2, table2 = gr.update(visible=False), gr.update(value=df2, visible=True)
        title1, title2 = gr.update(), slot_title(new_s2, 2)
        btn1, btn2 = gr.update(), gr.update(value="📄 Show PDF")

    stage1 = get_stage(stages, new_s1[1] if new_s1 else None)
    stage2 = get_stage(stages, new_s2[1] if new_s2 else None)
    status = (f"Loaded **{candidate_name}** into Slot {target_slot} — "
              f"{len(keywords)} keyword(s) highlighted.")

    return (
        html1, table1, new_s1,
        html2, table2, new_s2,
        new_active, new_slot1_view, new_slot2_view,
        btn1, btn2,
        status, title1, title2,
        stage_status_md(stage1), stage_status_md(stage2),
    )


def _delete_file(path):
    if not path:
        return
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception as e:
        logger.warning(f"Could not delete {path}: {e}")


def clear_slot1(slot1, slot2, active_slot):
    """9 outputs."""
    if slot1:
        try:
            _delete_file(slot1[0])
        except Exception:
            pass
    return (
        gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
        gr.update(visible=False), None, 1, "table",
        gr.update(value="📄 Show PDF"),
        "", "### Preview Slot 1",
        stage_status_md(DEFAULT_STAGE),
    )


def clear_slot2(slot1, slot2, active_slot):
    """9 outputs."""
    if slot2:
        try:
            _delete_file(slot2[0])
        except Exception:
            pass
    new_active = 1 if slot1 is None else 2
    return (
        gr.update(value=EMPTY_PREVIEW_HTML, visible=True),
        gr.update(visible=False), None, new_active, "table",
        gr.update(value="📄 Show PDF"),
        "", "### Preview Slot 2",
        stage_status_md(DEFAULT_STAGE),
    )