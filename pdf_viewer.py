"""PDF keyword highlighting + temp-file management (no Gradio)."""
from __future__ import annotations

import re
import tempfile
import uuid
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import pymupdf as fitz

_TEMP_DIR = Path(tempfile.gettempdir()) / "resume_screener_highlights"
_TEMP_DIR.mkdir(parents=True, exist_ok=True)


def _normalize(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _clean_keywords(keywords: Iterable[str]) -> List[str]:
    seen, out = set(), []
    for kw in keywords:
        if not kw:
            continue
        kw = kw.strip()
        if len(kw) < 2:
            continue
        key = _normalize(kw)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(kw)
    return out


def highlight_keywords_in_pdf(
        pdf_path: str,
        keywords: Iterable[str],
        *,
        max_keywords: int = 40,
        color: Tuple[float, float, float] = (1.0, 0.9, 0.0),
        open_result: bool = False,
) -> str:
    src = Path(pdf_path)
    if not src.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    kws = _clean_keywords(keywords)[:max_keywords]
    try:
        doc = fitz.open(str(src))
    except Exception as e:
        raise RuntimeError(f"Could not open PDF {pdf_path}: {e}") from e

    total_hits = 0
    try:
        for kw in kws:
            for page in doc:
                try:
                    rects = page.search_for(kw, quads=False)
                except Exception:
                    rects = []
                for rect in rects:
                    try:
                        annot = page.add_highlight_annot(rect)
                        annot.set_colors(stroke=color)
                        annot.update()
                        total_hits += 1
                    except Exception:
                        continue
        out_path = _TEMP_DIR / f"highlight_{uuid.uuid4().hex[:10]}_{src.stem}.pdf"
        doc.save(str(out_path), garbage=3, deflate=True)
    finally:
        doc.close()

    if open_result:
        try:
            import webbrowser
            webbrowser.open(out_path.as_uri())
        except Exception:
            pass
    print(f"[pdf_viewer] Highlighted {total_hits} hit(s) → {out_path}")
    return str(out_path)


def cleanup_old_highlights(max_age_seconds: int = 3600) -> int:
    import os, time
    now = time.time()
    deleted = 0
    for f in _TEMP_DIR.glob("highlight_*.pdf"):
        try:
            if now - f.stat().st_mtime > max_age_seconds:
                os.remove(f)
                deleted += 1
        except OSError:
            continue
    return deleted


def get_keywords_for_row(full_results_df, row_index: int, *, keyword_column: str = "Extracted Keywords"):
    if full_results_df is None or not hasattr(full_results_df, "iloc"):
        return None, [], None
    if row_index < 0 or row_index >= len(full_results_df):
        return None, [], None
    row = full_results_df.iloc[row_index]
    raw_kw = row.get(keyword_column, "") or ""
    keywords = ([str(k) for k in raw_kw] if isinstance(raw_kw, (list, tuple))
                else [k.strip() for k in str(raw_kw).split(",") if k.strip()])
    return row.get("PDF Path"), keywords, row.get("Candidate Name")


def purge_all_highlights() -> int:
    import os
    deleted = 0
    for f in _TEMP_DIR.glob("highlight_*.pdf"):
        try:
            os.remove(f); deleted += 1
        except OSError:
            continue
    project_root = Path(__file__).parent.resolve()
    for f in project_root.glob("highlight_*.pdf"):
        try:
            os.remove(f); deleted += 1
        except OSError:
            continue
    return deleted