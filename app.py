"""Gradio entry point."""
import logging
import os
import socket
import tempfile
import datetime

import gradio as gr

from callbacks import process_resumes, on_row_select, clear_slot1, clear_slot2
from filter_callbacks import (
    add_keywords, on_filters_changed, clear_all_filters,
    import_keywords_from_file, toggle_slot_view, toggle_sort_click, toggle_role_filter,
)
from pdf_viewer import purge_all_highlights
from pipeline_ui import (
    build_stage_widget,
    on_advance_slot1, on_advance_slot2, on_reject_slot1, on_reject_slot2,
)
from results_callbacks import (
    open_save_dialog, cancel_save_dialog, save_to_db, save_csv_only,
    open_load_dialog, cancel_load_dialog, delete_selected_run, load_selected_run,
)
from results_ui import build_save_dialog, build_load_dialog
from resume_filter import MAX_FILTER_KEYWORDS
from ui_helpers import EMPTY_PREVIEW_HTML, empty_match_df
from ui_styles import CSS, SCROLL_LEFT_JS, SCROLL_RIGHT_JS
from mass_email import (
    get_emails_by_stage, build_gmail_url, build_mailto_url,
    chunk_recipients, build_gcal_url
)

logger = logging.getLogger(__name__)


def _is_gradio_v6_plus() -> bool:
    try:
        return int(str(gr.__version__).split(".")[0]) >= 6
    except Exception:
        return False


def _find_free_port(start: int = 7860, end: int = 7920) -> int:
    for port in range(start, end):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(("0.0.0.0", port))
                return port
        except OSError:
            continue
    return start


def _parse_datetime_safe(year_str, month_str, day_str, hour_str, min_str) -> datetime.datetime:
    """Builds a datetime from year/month/day/hour/minute dropdown selections."""
    try:
        year = int(year_str)
        month = int(month_str)
        day = int(day_str)
        hour = int(hour_str)
        minute = int(min_str)
        return datetime.datetime(year, month, day, hour, minute)
    except (TypeError, ValueError) as e:
        raise ValueError(
            f"Invalid date/time: year={year_str}, month={month_str}, day={day_str}, "
            f"hour={hour_str}, min={min_str} ({e})"
        )


def create_gradio_interface():
    try:
        purge_all_highlights()
    except Exception:
        pass

    kwargs = {"title": "Resume Screening System"}
    if not _is_gradio_v6_plus():
        kwargs["theme"] = gr.themes.Soft()
        kwargs["css"] = CSS

    with gr.Blocks(**kwargs) as interface:
        # ---- State ----
        full_results_state = gr.State(value=None)
        view_state = gr.State(value=None)
        keyword_choices_state = gr.State(value=[])
        slot1_state = gr.State(value=None)
        slot2_state = gr.State(value=None)
        active_slot_state = gr.State(value=1)
        slot1_view_mode = gr.State(value="table")
        slot2_view_mode = gr.State(value="table")
        stages_state = gr.State(value={})

        reranker_on_state = gr.State(value=True)
        role_filter_state = gr.State(value="All")
        sort_mode_state = gr.State(value="bert")

        # ---- Top inline row ----
        with gr.Row(elem_classes=["top-row"]):
            with gr.Column(scale=3):
                resume_dir = gr.File(
                    label="Resume Folder",
                    file_count="multiple", file_types=[".pdf", ".docx"], height=200)
            with gr.Column(scale=3, elem_classes=["filter-block"]):
                filter_keywords_input = gr.Textbox(
                    label="🔎 Filter keywords",
                    placeholder="e.g. python, machine learning, sql",
                    info="Comma-separated; case-insensitive; phrases OK.", lines=1)
                with gr.Row():
                    add_filters_btn = gr.Button("➕ Add", size="sm", variant="secondary", scale=2)
                    clear_filters_btn = gr.Button("✖ Clear", size="sm", variant="stop", scale=1)
                    import_keywords_btn = gr.UploadButton(
                        "📄 Import file", size="sm", scale=2,
                        file_types=[".docx", ".txt", ".pdf"])
                    scroll_left_btn = gr.Button("◀", size="sm", scale=0, min_width=34,
                                                elem_classes=["scroll-arrow"])
                    scroll_right_btn = gr.Button("▶", size="sm", scale=0, min_width=34,
                                                 elem_classes=["scroll-arrow"])
                active_filters_cb = gr.CheckboxGroup(
                    choices=[], value=[],
                    label=f"Active filters (max {MAX_FILTER_KEYWORDS})",
                    elem_classes=["filter-checkbox"])
                filter_status = gr.Markdown("")
            with gr.Column(scale=3):
                jd_file = gr.File(label="Job Description (PDF / DOCX)",
                                  file_count="single", file_types=[".pdf", ".docx"])
            with gr.Column(scale=1):
                top_n = gr.Number(label="Top N", value=100, minimum=1, maximum=500, step=1)
                use_reranker = gr.Checkbox(label="Rerank (BERT)", value=True,
                                           info="OFF = SBERT only.")

        # ---- Action row ----
        with gr.Row():
            process_btn = gr.Button("🔍 Screen Resumes", variant="primary", scale=2)
            save_btn = gr.Button("💾 Save Results", variant="secondary", scale=1)
            load_btn = gr.Button("📂 Load Results", variant="secondary", scale=1)
            role_filter_btn = gr.Button("👥 Filter: All", variant="secondary", scale=1)
            toggle_sort_btn = gr.Button("📊 Sort: Keyword %", variant="secondary", scale=1)
            email_stage_btn = gr.Button("📨 Email Stage", variant="secondary", scale=1)
            schedule_btn = gr.Button("📅 Schedule Interview", variant="secondary", scale=1)

        processing_banner = gr.Markdown(value="", visible=False)

        # ---- Tabs ----
        with gr.Tabs():
            with gr.Tab("Results & Preview"):
                with gr.Row():
                    with gr.Column(scale=15, min_width=180):
                        results_output = gr.Dataframe(
                            label="Candidates", interactive=False,
                            headers=["Candidate Name"],
                            column_widths=["auto"],
                            wrap=True, elem_classes=["name-table"])
                    with gr.Column(scale=85):
                        with gr.Row():
                            with gr.Column(scale=1):
                                with gr.Row():
                                    slot1_title = gr.Markdown("### Preview Slot 1")
                                    slot1_toggle_btn = gr.Button(
                                        "📄 Show PDF", variant="secondary",
                                        size="sm", scale=0, min_width=110)
                                    clear1_btn = gr.Button("✖ Clear", variant="stop",
                                                           size="sm", scale=0)
                                slot1_stage_md, slot1_advance_btn, slot1_reject_btn = \
                                    build_stage_widget(1)
                                slot1_table = gr.Dataframe(
                                    value=empty_match_df(), interactive=False,
                                    wrap=True, column_widths=["80px", "auto"],
                                    visible=False, elem_classes=["match-table"])
                                slot1_html = gr.HTML(
                                    value=EMPTY_PREVIEW_HTML, visible=True,
                                    label="Preview 1")
                            with gr.Column(scale=1):
                                with gr.Row():
                                    slot2_title = gr.Markdown("### Preview Slot 2")
                                    slot2_toggle_btn = gr.Button(
                                        "📄 Show PDF", variant="secondary",
                                        size="sm", scale=0, min_width=110)
                                    clear2_btn = gr.Button("✖ Clear", variant="stop",
                                                           size="sm", scale=0)
                                slot2_stage_md, slot2_advance_btn, slot2_reject_btn = \
                                    build_stage_widget(2)
                                slot2_table = gr.Dataframe(
                                    value=empty_match_df(), interactive=False,
                                    wrap=True, column_widths=["80px", "auto"],
                                    visible=False, elem_classes=["match-table"])
                                slot2_html = gr.HTML(
                                    value=EMPTY_PREVIEW_HTML, visible=True,
                                    label="Preview 2")
                        preview_status = gr.Markdown("")
                summary_output = gr.Markdown(label="Summary")

            with gr.Tab("Help"):
                gr.Markdown(f"""
                ### How to use
                1. Select resume folder + job description
                2. Click **🔍 Screen Resumes**
                3. Click a candidate to load them into an empty preview slot

                ### Preview slots
                - **Keyword-match table** by default (✅/❌ per keyword)
                - Click **📄 Show PDF / 📊 Show Table** to toggle

                ### Sorting & Filtering
                - **👥 Filter** cycles through pipeline stages (All → Screened → Interviewing...)
                - **📊 Sort** toggles between Keyword % and ML Score (BERT/SBERT)

                ### Mass Email & Scheduling
                - Click **📨 Email Stage** to generate Gmail BCC links.
                - Click **📅 Schedule Interview** to stagger Google Calendar links. Pick year/month/day from dropdowns plus start time and duration; the app calculates each candidate's time slot automatically.

                ### Persistence
                - Saved runs live in `./data/results.db`
                """)

        # ---- Modals ----
        (save_dialog, save_name_input, save_confirm_btn,
         save_csv_btn, save_cancel_btn, save_dialog_status) = build_save_dialog()
        (load_dialog, load_radio, load_confirm_btn,
         load_delete_btn, load_cancel_btn, load_dialog_status) = build_load_dialog()

        # Email Modal
        with gr.Column(visible=False, elem_classes=["modal-overlay"]) as email_dialog:
            with gr.Column(elem_classes=["modal-box"]):
                gr.Markdown("### 📨 Send Mass Email")
                stage_selector = gr.Dropdown(
                    choices=["Screened", "Interviewing", "Offered", "Hired"],
                    value="Screened",
                    label="Target hiring stage",
                )
                email_status = gr.Markdown("")
                email_links = gr.HTML("")
                with gr.Row():
                    build_email_btn = gr.Button("🔗 Generate Email Links", variant="primary", scale=2)
                    cancel_email_btn = gr.Button("Cancel", variant="stop", scale=1)

        # Interview Scheduling Modal
        with gr.Column(visible=False, elem_classes=["modal-overlay"]) as interview_dialog:
            with gr.Column(elem_classes=["modal-box"]):
                gr.Markdown("### 📅 Schedule Interviews")
                int_stage = gr.Dropdown(
                    choices=["Screened", "Interviewing", "Offered", "Hired"],
                    value="Screened",
                    label="Target hiring stage",
                )

                # Date (dropdowns) + Time + Duration
                with gr.Row():
                    int_year = gr.Dropdown(
                        choices=[str(y) for y in range(2026, 3027)],
                        value="2026",
                        label="📅 Year",
                    )
                    int_month = gr.Dropdown(
                        choices=[f"{m:02d}" for m in range(1, 13)],
                        value="01",
                        label="Month",
                    )
                    int_day = gr.Dropdown(
                        choices=[f"{d:02d}" for d in range(1, 32)],
                        value="01",
                        label="Day",
                    )
                    int_hour = gr.Dropdown(
                        choices=[f"{i:02d}" for i in range(24)],
                        value="09",
                        label="Hour (24h)",
                    )
                    int_minute = gr.Dropdown(
                        choices=[f"{i:02d}" for i in range(60)],
                        value="00",
                        label="Minute",
                    )
                    int_duration = gr.Number(
                        label="Mins per candidate", value=30, minimum=5, maximum=120)

                int_title = gr.Textbox(label="Event Title", value="Interview")
                int_desc = gr.Textbox(label="Description", value="Interview for the position.")
                int_location = gr.Textbox(label="Location / Video Link (optional)")
                int_status = gr.Markdown("")
                int_links = gr.HTML("")
                with gr.Row():
                    build_int_btn = gr.Button("🔗 Generate Calendar Links", variant="primary", scale=2)
                    cancel_int_btn = gr.Button("Cancel", variant="stop", scale=1)

        # ---- Core Event Wiring ----

        process_btn.click(
            fn=lambda: gr.update(value="⏳ **Screening resumes…**", visible=True),
            inputs=None, outputs=[processing_banner],
        ).then(
            fn=process_resumes,
            inputs=[resume_dir, jd_file, top_n, use_reranker],
            outputs=[
                results_output, full_results_state, view_state,
                slot1_html, slot1_table, slot1_state,
                slot2_html, slot2_table, slot2_state,
                active_slot_state, slot1_view_mode, slot2_view_mode,
                slot1_toggle_btn, slot2_toggle_btn,
                summary_output, slot1_title, slot2_title,
                keyword_choices_state, active_filters_cb, stages_state,
                slot1_stage_md, slot2_stage_md,
                reranker_on_state, role_filter_state, sort_mode_state,
                role_filter_btn, toggle_sort_btn
            ],
        ).then(
            fn=lambda: gr.update(visible=False),
            inputs=None, outputs=[processing_banner],
        )

        # ---- Save Flow ----
        save_btn.click(fn=open_save_dialog, inputs=[full_results_state],
                       outputs=[save_dialog, save_name_input, save_dialog_status])
        save_confirm_btn.click(
            fn=save_to_db,
            inputs=[save_name_input, full_results_state, summary_output, stages_state],
            outputs=[save_dialog, save_dialog_status, save_name_input])
        save_csv_btn.click(fn=save_csv_only, inputs=[full_results_state],
                           outputs=[save_dialog_status])
        save_cancel_btn.click(fn=cancel_save_dialog, inputs=None,
                              outputs=[save_dialog, save_dialog_status])

        # ---- Load Flow ----
        load_btn.click(fn=open_load_dialog, inputs=None,
                       outputs=[load_dialog, load_radio, load_dialog_status])
        load_confirm_btn.click(
            fn=load_selected_run, inputs=[load_radio],
            outputs=[
                results_output, full_results_state, view_state,
                slot1_html, slot1_table, slot1_state,
                slot2_html, slot2_table, slot2_state,
                active_slot_state, slot1_view_mode, slot2_view_mode,
                slot1_toggle_btn, slot2_toggle_btn,
                summary_output, slot1_title, slot2_title,
                keyword_choices_state, active_filters_cb, stages_state,
                slot1_stage_md, slot2_stage_md,
                reranker_on_state, role_filter_state, sort_mode_state,
                role_filter_btn, toggle_sort_btn,
                load_dialog, load_dialog_status,
            ])
        load_delete_btn.click(fn=delete_selected_run, inputs=[load_radio],
                              outputs=[load_radio, load_dialog_status])
        load_cancel_btn.click(fn=cancel_load_dialog, inputs=None,
                              outputs=[load_dialog, load_dialog_status])

        # ---- Sorting & Filtering ----
        toggle_sort_btn.click(
            fn=toggle_sort_click,
            inputs=[full_results_state, active_filters_cb, keyword_choices_state,
                    stages_state, role_filter_state, sort_mode_state, reranker_on_state],
            outputs=[results_output, view_state, full_results_state, sort_mode_state, toggle_sort_btn, filter_status]
        )

        role_filter_btn.click(
            fn=toggle_role_filter,
            inputs=[role_filter_state, full_results_state, active_filters_cb, stages_state],
            outputs=[role_filter_state, role_filter_btn, results_output, view_state]
        )

        add_filters_btn.click(
            fn=add_keywords,
            inputs=[keyword_choices_state, active_filters_cb, filter_keywords_input],
            outputs=[keyword_choices_state, active_filters_cb, filter_keywords_input, filter_status])
        import_keywords_btn.upload(
            fn=import_keywords_from_file,
            inputs=[import_keywords_btn, keyword_choices_state, active_filters_cb],
            outputs=[keyword_choices_state, active_filters_cb, filter_status])
        active_filters_cb.change(
            fn=on_filters_changed,
            inputs=[full_results_state, active_filters_cb, stages_state, role_filter_state],
            outputs=[results_output, view_state])
        clear_filters_btn.click(
            fn=clear_all_filters, inputs=[full_results_state, stages_state, role_filter_state],
            outputs=[keyword_choices_state, active_filters_cb, filter_status, results_output, view_state])

        scroll_left_btn.click(fn=None, js=SCROLL_LEFT_JS, queue=False)
        scroll_right_btn.click(fn=None, js=SCROLL_RIGHT_JS, queue=False)

        # ---- Preview Slots ----
        results_output.select(
            fn=on_row_select,
            inputs=[view_state, slot1_state, slot2_state, active_slot_state,
                    slot1_view_mode, slot2_view_mode, stages_state, keyword_choices_state],
            outputs=[
                slot1_html, slot1_table, slot1_state,
                slot2_html, slot2_table, slot2_state,
                active_slot_state, slot1_view_mode, slot2_view_mode,
                slot1_toggle_btn, slot2_toggle_btn,
                preview_status, slot1_title, slot2_title,
                slot1_stage_md, slot2_stage_md,
            ])

        clear1_btn.click(
            fn=clear_slot1,
            inputs=[slot1_state, slot2_state, active_slot_state],
            outputs=[slot1_html, slot1_table, slot1_state,
                     active_slot_state, slot1_view_mode, slot1_toggle_btn,
                     preview_status, slot1_title, slot1_stage_md])
        clear2_btn.click(
            fn=clear_slot2,
            inputs=[slot1_state, slot2_state, active_slot_state],
            outputs=[slot2_html, slot2_table, slot2_state,
                     active_slot_state, slot2_view_mode, slot2_toggle_btn,
                     preview_status, slot2_title, slot2_stage_md])

        slot1_toggle_btn.click(
            fn=toggle_slot_view,
            inputs=[slot1_state, slot1_view_mode, full_results_state, keyword_choices_state],
            outputs=[slot1_html, slot1_table, slot1_view_mode, slot1_toggle_btn])
        slot2_toggle_btn.click(
            fn=toggle_slot_view,
            inputs=[slot2_state, slot2_view_mode, full_results_state, keyword_choices_state],
            outputs=[slot2_html, slot2_table, slot2_view_mode, slot2_toggle_btn])

        # ---- Pipeline Advances ----
        slot1_advance_btn.click(
            fn=on_advance_slot1,
            inputs=[slot1_state, stages_state, full_results_state, active_filters_cb, role_filter_state],
            outputs=[stages_state, results_output, view_state, slot1_stage_md])
        slot1_reject_btn.click(
            fn=on_reject_slot1,
            inputs=[slot1_state, stages_state, full_results_state, active_filters_cb, role_filter_state],
            outputs=[stages_state, results_output, view_state, slot1_stage_md])
        slot2_advance_btn.click(
            fn=on_advance_slot2,
            inputs=[slot2_state, stages_state, full_results_state, active_filters_cb, role_filter_state],
            outputs=[stages_state, results_output, view_state, slot2_stage_md])
        slot2_reject_btn.click(
            fn=on_reject_slot2,
            inputs=[slot2_state, stages_state, full_results_state, active_filters_cb, role_filter_state],
            outputs=[stages_state, results_output, view_state, slot2_stage_md])

        # ---- Mass Email ----
        def open_email_modal():
            return gr.update(visible=True), "", ""

        def cancel_email():
            return gr.update(visible=False), "", ""

        def generate_email_links(full_results_df, stages, stage_choice):
            if full_results_df is None or getattr(full_results_df, "empty", True):
                return "⚠️ Run a screening first.", ""
            emails = get_emails_by_stage(full_results_df, stages, stage_choice)
            if not emails:
                return f"ℹ️ No real emails found for stage '{stage_choice}'.", ""

            chunks = chunk_recipients(emails)
            links_html = "<div style='margin-top:12px;'>"
            for i, chunk in enumerate(chunks, 1):
                gmail = build_gmail_url(chunk)
                mailto = build_mailto_url(chunk)
                links_html += (
                    f"<div style='margin-bottom:8px; padding:8px; background:#f9fafb; border:1px solid #e5e7eb; border-radius:6px;'>"
                    f"<strong>Batch {i}</strong> ({len(chunk)} recipients): "
                    f"<a href='{gmail}' target='_blank' style='background:#dc2626;color:#fff;padding:6px 12px;"
                    f"border-radius:4px;text-decoration:none;margin-left:8px;font-weight:bold;'>Open in Gmail</a> "
                    f"<a href='{mailto}' style='background:#6b7280;color:#fff;padding:6px 12px;"
                    f"border-radius:4px;text-decoration:none;margin-left:8px;font-weight:bold;'>Default Mail App</a>"
                    f"</div>"
                )
            links_html += "</div>"
            return f"✅ {len(emails)} recipient(s) ready. BCC is pre-filled.", links_html

        email_stage_btn.click(
            fn=open_email_modal, inputs=None,
            outputs=[email_dialog, email_status, email_links])
        cancel_email_btn.click(
            fn=cancel_email, inputs=None,
            outputs=[email_dialog, email_status, email_links])
        build_email_btn.click(
            fn=generate_email_links,
            inputs=[full_results_state, stages_state, stage_selector],
            outputs=[email_status, email_links])

        # ---- Schedule Interviews ----
        def open_interview_modal():
            return gr.update(visible=True), "", ""

        def cancel_interview():
            return gr.update(visible=False), "", ""

        def generate_interview_links(
                full_results_df, stages, stage_choice,
                year_str, month_str, day_str, hour_str, min_str,
                duration, title, desc, location):
            if full_results_df is None or getattr(full_results_df, "empty", True):
                return "⚠️ Run a screening first.", ""

            try:
                start_dt = _parse_datetime_safe(year_str, month_str, day_str, hour_str, min_str)
            except Exception as e:
                return f"⚠️ Invalid date/time: {e}", ""

            if "Email" not in full_results_df.columns or "PDF Path" not in full_results_df.columns:
                return "⚠️ No email data available.", ""

            candidates = []
            for _, row in full_results_df.iterrows():
                pdf_path = str(row.get("PDF Path", ""))
                stage = stages.get(pdf_path, "Screened")
                if stage != stage_choice:
                    continue
                email = str(row.get("Email") or "").strip().lower()
                name = str(row.get("Candidate Name") or "Candidate")
                if not email or email == "placeholder@gmail.com":
                    continue
                candidates.append((name, email))

            if not candidates:
                return f"ℹ️ No candidates with real emails in stage '{stage_choice}'.", ""

            links_html = "<div style='margin-top:12px; max-height:400px; overflow-y:auto;'>"
            current_start = start_dt

            for name, email in candidates:
                current_end = current_start + datetime.timedelta(minutes=int(duration))
                gcal = build_gcal_url(f"{title} - {name}", current_start, current_end, desc, location, email)

                time_label = (
                    f"{current_start.strftime('%Y-%m-%d %H:%M')} - "
                    f"{current_end.strftime('%H:%M')}"
                )

                links_html += (
                    f"<div style='margin-bottom:8px; padding:12px; background:#f9fafb; border:1px solid #e5e7eb; border-radius:6px; display:flex; justify-content:space-between; align-items:center;'>"
                    f"<div><strong>{name}</strong> <br><span style='font-size:12px;color:#666;'>{email}</span> <br><span style='font-size:12px;color:#2563eb; font-weight:bold;'>⏰ {time_label}</span></div>"
                    f"<a href='{gcal}' target='_blank' "
                    f"onclick=\"this.style.background='#10b981';this.textContent='✅ Scheduled';\" "
                    f"style='background:#4285f4;color:#fff;padding:6px 12px;"
                    f"border-radius:4px;text-decoration:none;font-weight:bold; font-size:13px;'>📅 Schedule</a>"
                    f"</div>")

                current_start = current_end

            links_html += "</div>"
            return (
                f"✅ Generated staggered links for {len(candidates)} candidate(s) "
                f"starting {start_dt.strftime('%Y-%m-%d %H:%M')}.",
                links_html,
            )

        schedule_btn.click(
            fn=open_interview_modal, inputs=None,
            outputs=[interview_dialog, int_status, int_links])
        cancel_int_btn.click(
            fn=cancel_interview, inputs=None,
            outputs=[interview_dialog, int_status, int_links])
        build_int_btn.click(
            fn=generate_interview_links,
            inputs=[
                full_results_state, stages_state, int_stage,
                int_year, int_month, int_day, int_hour, int_minute,
                int_duration, int_title, int_desc, int_location,
            ],
            outputs=[int_status, int_links]
        )

    return interface


if __name__ == "__main__":
    is_v6 = _is_gradio_v6_plus()
    port = _find_free_port()
    interface = create_gradio_interface()
    launch_kwargs = dict(
        share=False, server_name="0.0.0.0", server_port=port,
        allowed_paths=[os.getcwd(), tempfile.gettempdir()],
        show_error=True,
    )
    if is_v6:
        launch_kwargs["theme"] = gr.themes.Soft()
        launch_kwargs["css"] = CSS
    print(f"\n>>> Launching on http://localhost:{port}\n")
    interface.launch(**launch_kwargs)