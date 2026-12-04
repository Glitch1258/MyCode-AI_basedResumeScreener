"""Public resume-upload page (served on its own port)."""
from __future__ import annotations

import os
import shutil
import uuid

import gradio as gr

# Option 3: env-var override, fallback to folder next to this file.
UPLOAD_DIR = os.environ.get("RESUME_UPLOAD_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "uploadedResume"
)
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _resolve_file(f):
    """Return (src_path, original_filename) for Gradio 4/5 file objects."""
    if hasattr(f, "path") and not isinstance(f, str):        # Gradio 5+ FileData
        src = f.path
        return src, (getattr(f, "orig_name", None) or os.path.basename(src))
    if hasattr(f, "name"):                                    # Gradio 4 NamedString
        src = f.name
        return src, (getattr(f, "orig_name", None) or os.path.basename(src))
    return str(f), os.path.basename(str(f))


def _save_uploads(files):
    if not files:
        return "⚠️ No files selected."
    try:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
    except Exception as e:
        return f"❌ Could not create upload folder: {e}"

    saved, skipped = 0, 0
    for f in files:
        try:
            src, orig_name = _resolve_file(f)
            if not orig_name.lower().endswith((".pdf", ".docx")):
                skipped += 1
                continue
            dest = os.path.join(UPLOAD_DIR, orig_name)
            if os.path.exists(dest):
                stem, ext = os.path.splitext(orig_name)
                dest = os.path.join(UPLOAD_DIR, f"{stem}_{uuid.uuid4().hex[:6]}{ext}")
            shutil.copyfile(src, dest)
            saved += 1
        except Exception:
            skipped += 1

    msg = f"✅ Uploaded {saved} file(s)."
    if skipped:
        msg += f" Skipped {skipped} (unsupported or failed)."
    return msg


def build_upload_interface():
    """Tiny Blocks UI for candidates."""
    with gr.Blocks(title="Upload Your Resume") as ui:
        gr.Markdown("# 📄 Upload Your Resume")
        gr.Markdown("Drag & drop your resume (PDF or DOCX) below and click **Upload**.")
        files = gr.File(
            label="Resume(s)",
            file_count="multiple",
            file_types=[".pdf", ".docx"],
            height=220,
        )
        upload_btn = gr.Button("⬆️ Upload", variant="primary")
        status = gr.Markdown("")
        upload_btn.click(fn=_save_uploads, inputs=[files], outputs=[status])
    return ui