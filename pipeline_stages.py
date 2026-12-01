"""Hiring-stage (pipeline) pure logic."""
from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd

STAGES: List[str] = ["Screened", "Interviewing", "Offered", "Hired"]
REJECTED = "Rejected"
DEFAULT_STAGE = "Screened"
ALL_STAGES: List[str] = STAGES + [REJECTED]


def default_stage() -> str:
    return DEFAULT_STAGE


def is_valid_stage(stage: str) -> bool:
    return stage in ALL_STAGES


def is_terminal(stage: str) -> bool:
    return stage in ("Hired", REJECTED)


def next_stage(stage: str) -> Optional[str]:
    if stage not in STAGES:
        return None
    idx = STAGES.index(stage)
    return None if idx >= len(STAGES) - 1 else STAGES[idx + 1]


def stage_index(stage: str) -> int:
    return STAGES.index(stage) if stage in STAGES else -1


def initialize_stages(full_results_df: Optional[pd.DataFrame]) -> Dict[str, str]:
    if full_results_df is None or getattr(full_results_df, "empty", True):
        return {}
    if "PDF Path" not in full_results_df.columns:
        return {}
    return {str(p): DEFAULT_STAGE for p in full_results_df["PDF Path"]}


def get_stage(stages: Optional[Dict[str, str]], pdf_path: Optional[str]) -> str:
    if not stages or not pdf_path:
        return DEFAULT_STAGE
    s = stages.get(str(pdf_path), DEFAULT_STAGE)
    return s if is_valid_stage(s) else DEFAULT_STAGE


def set_stage(stages: Optional[Dict[str, str]], pdf_path: Optional[str],
              stage: str) -> Dict[str, str]:
    out = dict(stages or {})
    if not pdf_path:
        return out
    out[str(pdf_path)] = stage if is_valid_stage(stage) else DEFAULT_STAGE
    return out


def advance_stage(stages: Optional[Dict[str, str]], pdf_path: Optional[str]) -> Dict[str, str]:
    nxt = next_stage(get_stage(stages, pdf_path))
    return dict(stages or {}) if nxt is None else set_stage(stages, pdf_path, nxt)


def reject_stage(stages: Optional[Dict[str, str]], pdf_path: Optional[str]) -> Dict[str, str]:
    return dict(stages or {}) if get_stage(stages, pdf_path) == REJECTED \
        else set_stage(stages, pdf_path, REJECTED)


def stage_badge(stage: str) -> str:
    return {
        "Screened": "🟦 Screened", "Interviewing": "🟨 Interviewing",
        "Offered": "🟪 Offered", "Hired": "🟩 Hired", "Rejected": "🟥 Rejected",
    }.get(stage, f"⬜ {stage}")