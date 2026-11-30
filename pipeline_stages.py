"""pipeline_stages.py — Pure logic for hiring-stage (pipeline) automation.

No Gradio imports. Mirrors rating.py: stages are stored in a plain dict keyed
by the candidate's PDF path, so they stay stable across filtering/sorting and
can be persisted alongside ratings in results_store.py.

Stage flow (forward-only):
    Screened -> Interviewing -> Offered -> Hired
Any active stage can transition to Rejected. Rejected is terminal.
"""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

# Ordered forward pipeline. Index == stage number.
STAGES: List[str] = ["Screened", "Interviewing", "Offered", "Hired"]
REJECTED = "Rejected"
DEFAULT_STAGE = "Screened"

# Valid stages a candidate may currently be in.
ALL_STAGES: List[str] = STAGES + [REJECTED]


# --------------------------------------------------------------------------- #
# Basic queries
# --------------------------------------------------------------------------- #
def default_stage() -> str:
    return DEFAULT_STAGE


def is_valid_stage(stage: str) -> bool:
    return stage in ALL_STAGES


def is_terminal(stage: str) -> bool:
    """Hired and Rejected are terminal — cannot advance further."""
    return stage in ("Hired", REJECTED)


def next_stage(stage: str) -> Optional[str]:
    """Return the next forward stage, or None if terminal/unknown."""
    if stage not in STAGES:
        return None
    idx = STAGES.index(stage)
    if idx >= len(STAGES) - 1:
        return None  # already Hired
    return STAGES[idx + 1]


def stage_index(stage: str) -> int:
    """0..3 for active stages; -1 for Rejected/unknown."""
    return STAGES.index(stage) if stage in STAGES else -1


# --------------------------------------------------------------------------- #
# State init / mutation (mirrors rating.py API shape)
# --------------------------------------------------------------------------- #
def initialize_stages(full_results_df: Optional[pd.DataFrame]) -> Dict[str, str]:
    """Return {pdf_path: DEFAULT_STAGE} for every candidate."""
    if full_results_df is None or getattr(full_results_df, "empty", True):
        return {}
    if "PDF Path" not in full_results_df.columns:
        return {}
    return {str(p): DEFAULT_STAGE for p in full_results_df["PDF Path"]}


def get_stage(stages: Optional[Dict[str, str]], pdf_path: Optional[str]) -> str:
    if not stages or not pdf_path:
        return DEFAULT_STAGE
    stage = stages.get(str(pdf_path), DEFAULT_STAGE)
    return stage if is_valid_stage(stage) else DEFAULT_STAGE


def set_stage(stages: Optional[Dict[str, str]], pdf_path: Optional[str],
              stage: str) -> Dict[str, str]:
    out = dict(stages or {})
    if not pdf_path:
        return out
    if not is_valid_stage(stage):
        stage = DEFAULT_STAGE
    out[str(pdf_path)] = stage
    return out


def advance_stage(stages: Optional[Dict[str, str]],
                  pdf_path: Optional[str]) -> Dict[str, str]:
    """Move a candidate one step forward. No-op if terminal."""
    current = get_stage(stages, pdf_path)
    nxt = next_stage(current)
    if nxt is None:
        return dict(stages or {})
    return set_stage(stages, pdf_path, nxt)


def reject_stage(stages: Optional[Dict[str, str]],
                 pdf_path: Optional[str]) -> Dict[str, str]:
    """Set a candidate to Rejected (allowed from any non-rejected stage)."""
    current = get_stage(stages, pdf_path)
    if current == REJECTED:
        return dict(stages or {})
    return set_stage(stages, pdf_path, REJECTED)


# --------------------------------------------------------------------------- #
# DataFrame helpers
# --------------------------------------------------------------------------- #
def apply_stages_to_df(full_results_df: Optional[pd.DataFrame],
                       stages: Dict[str, str]) -> Optional[pd.DataFrame]:
    """Return a copy with a 'Hiring Stage' column applied."""
    if full_results_df is None:
        return None
    out = full_results_df.copy()
    for k, v in full_results_df.attrs.items():
        out.attrs[k] = v
    if "PDF Path" in out.columns:
        out["Hiring Stage"] = out["PDF Path"].astype(str).map(
            lambda p: get_stage(stages, p)
        )
    else:
        out["Hiring Stage"] = DEFAULT_STAGE
    for k, v in full_results_df.attrs.items():
        out.attrs[k] = v
    return out


def stage_badge(stage: str) -> str:
    """Plain-text badge for use in Markdown status indicators."""
    icons = {
        "Screened": "🟦 Screened",
        "Interviewing": "🟨 Interviewing",
        "Offered": "🟪 Offered",
        "Hired": "🟩 Hired",
        "Rejected": "🟥 Rejected",
    }
    return icons.get(stage, f"⬜ {stage}")