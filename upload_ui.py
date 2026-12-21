"""Public resume-upload page (served on its own port)."""
from __future__ import annotations

import os
import re
import shutil
import unicodedata
import uuid

import gradio as gr

# Option 3: env-var override, fallback to folder next to this file.
UPLOAD_DIR = os.environ.get("RESUME_UPLOAD_DIR") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "uploadedResume"
)
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Hard cap on a single uploaded file. Guards against trivial DoS via
# giant PDFs / zip-bombs sent to a hostile-facing public port.
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB

# Windows reserved basenames (case-insensitive). Creating these on Windows
# either fails outright or produces a device handle instead of a file.
_WIN_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def _resolve_file(f):
    """Return (src_path, original_filename) for Gradio 4/5 file objects."""
    if hasattr(f, "path") and not isinstance(f, str):        # Gradio 5+ FileData
        src = f.path
        return src, (getattr(f, "orig_name", None) or os.path.basename(src))
    if hasattr(f, "name"):                                    # Gradio 4 NamedString
        src = f.name
        return src, (getattr(f, "orig_name", None) or os.path.basename(src))
    return str(f), os.path.basename(str(f))


def _sanitize_name(orig_name: str) -> str:
    """Return a safe, normalised filename that lives inside UPLOAD_DIR.

    Handles:
      - path traversal (strips directory components)
      - NUL bytes and control chars
      - leading dots (hidden files)
      - unicode normalisation (NFC)
      - characters that break URLs or are illegal on Windows
      - wrong extension
      - Windows reserved basenames (CON, PRN, COM1, ...)
      - over-length stems (filesystem limit)

    Preserves the user-meaningful part of the name (spaces, accents).
    Returns "" if the result is unusable.
    """
    name = os.path.basename(str(orig_name or "")).replace("\x00", "")
    name = "".join(c for c in name if c.isprintable()).strip().lstrip(".")
    if not name:
        return ""

    # Normalise unicode (composed form) but keep letters like é, ñ, 中.
    name = unicodedata.normalize("NFC", name)

    # Replace characters that break the iframe URL or are illegal on Windows.
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)

    # Enforce extension (case-insensitive).
    stem, ext = os.path.splitext(name)
    if ext.lower() not in (".pdf", ".docx"):
        return ""

    # Windows reserved basenames.
    if stem.lower() in _WIN_RESERVED:
        stem = f"_{stem}"

    # Trim to a safe length. 200 leaves room for " _<uuid6>" + extension
    # within the 255-byte filename limit most filesystems enforce.
    max_stem = 200
    if len(stem) > max_stem:
        stem = stem[:max_stem].rstrip(" .")

    # Trim trailing dots/spaces — Windows silently strips them, which
    # could collapse two distinct names to the same on-disk filename.
    stem = stem.rstrip(" .")

    if not stem:
        return ""
    return f"{stem}{ext.lower()}"


def _inside_upload_dir(path: str) -> bool:
    """True iff `path` (after realpath) is inside UPLOAD_DIR."""
    base = os.path.realpath(UPLOAD_DIR)
    target = os.path.realpath(path)
    return target == base or target.startswith(base + os.sep)


def _save_uploads(files):
    if not files:
        return "⚠️ No files selected."
    try:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
    except Exception as e:
        return f"❌ Could not create upload folder: {e}"

    saved, skipped, renamed = 0, 0, 0
    for f in files:
        try:
            src, orig_name = _resolve_file(f)

            safe = _sanitize_name(orig_name)
            if not safe:
                skipped += 1
                continue

            # Size cap (trivial DoS guard).
            try:
                if os.path.getsize(src) > MAX_UPLOAD_BYTES:
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue

            dest = os.path.join(UPLOAD_DIR, safe)
            if os.path.exists(dest):
                # Collision: preserve both uploads by suffixing a short uuid.
                stem, ext = os.path.splitext(safe)
                dest = os.path.join(
                    UPLOAD_DIR, f"{stem}_{uuid.uuid4().hex[:6]}{ext}"
                )
                renamed += 1

            # Defense in depth: never write outside UPLOAD_DIR.
            if not _inside_upload_dir(dest):
                skipped += 1
                continue

            shutil.copyfile(src, dest)
            saved += 1
        except Exception:
            skipped += 1

    msg = f"✅ Uploaded {saved} file(s)."
    if renamed:
        msg += f" Renamed {renamed} to avoid collision."
    if skipped:
        msg += f" Skipped {skipped} (unsupported, too large, or failed)."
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