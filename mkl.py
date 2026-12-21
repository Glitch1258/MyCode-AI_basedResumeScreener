#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
e2_to_latex.py

Reads the benchmark CSV (e2.csv) and emits a LaTeX file containing a
*landscape*, *multi-page* longtable that is listed in the List of Tables.

Usage:
    python e2_to_latex.py [input.csv] [output.tex]
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------
CSV_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("e2.csv")
TEX_PATH = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("benchmark_table.tex")

STANDALONE = True          # True -> emit a complete compilable document
N_DEC      = 2             # decimals for the "big" numbers
N_DEC_SMALL = 3            # decimals for the tiny stage timings

NUMERIC_COLS = [
    "total_s", "throughput_res_s", "peak_rss_mb",
    "extract_s", "preprocess_s", "sbert_s",
    "rerank_s", "rake_s", "email_s",
]

# --------------------------------------------------------------------------
# 1. load and clean
# --------------------------------------------------------------------------
def load_runs(path: Path) -> pd.DataFrame:
    """Return only the individual repetition rows (drop the summary rows)."""
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]

    if "_aggregate" not in df.columns:
        df["_aggregate"] = ""

    is_agg = (
        df["_aggregate"].astype(str).str.strip().str.lower()
        .isin({"true", "1", "yes"})
    )
    runs = df.loc[~is_agg].copy()

    for col in NUMERIC_COLS:
        if col in runs.columns:
            runs[col] = pd.to_numeric(runs[col], errors="coerce")

    runs["reranker"] = (
        runs["reranker"].astype(str).str.strip().str.lower()
        .map({"true": True, "false": False, "1": True, "0": False})
    )
    runs["n"] = pd.to_numeric(runs["n"], errors="coerce").astype("Int64")
    return runs


# --------------------------------------------------------------------------
# 2. aggregate the repetitions
# --------------------------------------------------------------------------
def summarise(runs: pd.DataFrame) -> pd.DataFrame:
    g = runs.groupby(["n", "reranker"], dropna=False)

    out = g.agg(
        total_mean=("total_s", "mean"),
        total_std =("total_s", "std"),
        thr_mean  =("throughput_res_s", "mean"),
        rss_max   =("peak_rss_mb", "max"),
        extract   =("extract_s", "mean"),
        preproc   =("preprocess_s", "mean"),
        sbert     =("sbert_s", "mean"),
        rerank    =("rerank_s", "mean"),
        rake      =("rake_s", "mean"),
        email     =("email_s", "mean"),
        reps      =("total_s", "count"),
    ).reset_index()

    # order: n ascending, reranker=True before reranker=False
    out["_r"] = out["reranker"].map({True: 0, False: 1}).fillna(2)
    out = (out.sort_values(["n", "_r"])
              .drop(columns="_r")
              .reset_index(drop=True))
    return out


# --------------------------------------------------------------------------
# 3. number formatting
# --------------------------------------------------------------------------
def fnum(x, dec: int = N_DEC) -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)) or pd.isna(x):
        return "--"
    return f"{x:,.{dec}f}"


def fpm(mean, std, dec: int = N_DEC) -> str:
    """mean ± std, gracefully degrading to a single number."""
    if pd.isna(mean):
        return "--"
    if pd.isna(std) or std == 0:
        return f"{mean:,.{dec}f}"
    return f"{mean:,.{dec}f} $\\pm$ {std:,.{dec}f}"


# --------------------------------------------------------------------------
# 4. build the longtable body
# --------------------------------------------------------------------------
def build_body(stats: pd.DataFrame) -> str:
    lines: list[str] = []
    prev_n = None

    for _, r in stats.iterrows():
        if prev_n is not None and r["n"] != prev_n:
            lines.append(r"\addlinespace[3pt]")
        prev_n = r["n"]

        cells = [
            f"{int(r['n'])}",
            "Yes" if r["reranker"] else "No",
            fpm(r["total_mean"], r["total_std"]),
            fnum(r["thr_mean"]),
            fnum(r["rss_max"], 1),
            fnum(r["extract"]),
            fnum(r["preproc"], N_DEC_SMALL),
            fnum(r["sbert"]),
            fnum(r["rerank"]),
            fnum(r["rake"], N_DEC_SMALL),
            fnum(r["email"], N_DEC_SMALL),
        ]
        lines.append(" & ".join(cells) + r" \\")

    return "\n".join(lines)


# --------------------------------------------------------------------------
# 5. LaTeX scaffolding
# --------------------------------------------------------------------------
TABLE_HEAD = r"""%% ---- landscape, multi-page, List-of-Tables aware table ----------------
\begin{longtable}{@{}l l c c c c c c c c c@{}}
\caption[Pipeline benchmark results]{%
  Retrieval-pipeline benchmark results as a function of the number of
  documents $n$ and of whether the neural reranker is enabled.
  ``Total time'' is reported as mean $\pm$ standard deviation over
  three repetitions; ``Throughput'' is the mean number of
  results returned per second; ``Peak RSS'' is the maximum resident
  set size observed; the last six columns give the mean wall-clock
  time of the individual pipeline stages.}
\label{tab:pipeline-benchmark}\\
\toprule
 & & \multicolumn{2}{c}{Run level} & Memory & \multicolumn{6}{c}{Per-stage time (s)} \\
\cmidrule(lr){3-4}\cmidrule(lr){6-11}
$n$ & Reranker & Total time (s) & Throughput (res/s) & Peak RSS (MB)
    & Extract & Preproc. & SBERT & Rerank & RAKE & Email \\
\midrule
\endfirsthead
\multicolumn{11}{@{}l}{\small\textit{Table~\thetable{} (continued from previous page)}}\\[2pt]
\toprule
 & & \multicolumn{2}{c}{Run level} & Memory & \multicolumn{6}{c}{Per-stage time (s)} \\
\cmidrule(lr){3-4}\cmidrule(lr){6-11}
$n$ & Reranker & Total time (s) & Throughput (res/s) & Peak RSS (MB)
    & Extract & Preproc. & SBERT & Rerank & RAKE & Email \\
\midrule
\endhead
\midrule
\multicolumn{11}{r@{}}{\small\textit{Continued on next page}}\\
\endfoot
\bottomrule
\endlastfoot
"""

TABLE_TAIL = r"""\end{longtable}
%% ---------------------------------------------------------------------
"""

PREAMBLE = r"""\documentclass[10pt]{article}
\usepackage[a4paper,landscape,margin=1.5cm]{geometry}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{booktabs}
\usepackage{longtable}
\usepackage{array}
\usepackage{pdflscape}      % rotates the PDF pages themselves
\usepackage{caption}
\captionsetup{font=small,labelfont=bf}
\setlength{\LTcapwidth}{\textwidth}

\begin{document}

% --- automatic List of Tables -------------------------------------------
\listoftables
\clearpage

% --- the table itself, on landscape page(s) -----------------------------
\begin{landscape}
"""

POSTAMBLE = r"""\end{landscape}

\end{document}
"""


# --------------------------------------------------------------------------
# 6. main
# --------------------------------------------------------------------------
def main() -> None:
    if not CSV_PATH.exists():
        sys.exit(f"error: input file not found: {CSV_PATH}")

    runs  = load_runs(CSV_PATH)
    stats = summarise(runs)

    table = TABLE_HEAD + build_body(stats) + "\n" + TABLE_TAIL

    if STANDALONE:
        tex = PREAMBLE + table + POSTAMBLE
    else:
        tex = table

    TEX_PATH.write_text(tex, encoding="utf-8")
    print(f"wrote {TEX_PATH}  ({len(stats)} table rows, "
          f"{len(runs)} individual runs parsed)")
    print("compile with:  pdflatex benchmark_table.tex  (twice)")


if __name__ == "__main__":
    main()