"""Generate LaTeX (PGFPlots) figures from e2.csv.
Run from the same directory as e2.csv:
    python make_figures.py
Output: performance_figures.tex  (paste-into-your-SRS fragment)
"""
import csv
import statistics
from pathlib import Path

CSV = Path("e2.csv")
OUT = Path("performance_figures.tex")

def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

def load(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def raw_series(rows, reranker, metric):
    """Return {N: [values]} from raw (non-aggregate) rows for a given mode."""
    out = {}
    for r in rows:
        if r["_aggregate"] == "True":
            continue
        if r["reranker"] != str(reranker):
            continue
        v = fnum(r.get(metric))
        if v is None:
            continue
        out.setdefault(int(r["n"]), []).append(v)
    return out

def median_series(rows, reranker, metric):
    d = raw_series(rows, reranker, metric)
    return {n: statistics.median(vs) for n, vs in d.items() if vs}

def mean_series(rows, reranker, metric):
    d = raw_series(rows, reranker, metric)
    return {n: statistics.mean(vs) for n, vs in d.items() if vs}

# ---------- Figure 1: latency & throughput vs N (dual axis) ----------
def fig_latency_throughput(rows):
    lat = median_series(rows, True, "total_s")
    thr = median_series(rows, True, "throughput_res_s")
    ns = sorted(lat)
    coord_lat = " ".join(f"({n},{lat[n]:.2f})" for n in ns)
    coord_thr = " ".join(f"({n},{thr[n]:.2f})" for n in ns if n in thr)
    return rf"""
%% Requires: \usepackage{{pgfplots}} \pgfplotsset{{compat=1.18}}
%% Requires \usepgfplotslibrary{{fillbetween}} optional (not needed here).
\begin{{figure}}[htbp]
  \centering
  \begin{{tikzpicture}}
    % Left axis: latency
    \begin{{axis}}[
      width=0.85\textwidth, height=0.50\textwidth,
      xlabel={{Number of resumes ($N$)}},
      ylabel={{Total latency (s)}},
      axis y line*=left, ymin=0,
      grid=major,
      legend style={{at={{(0.02,0.98)}}, anchor=north west}},
      scaled x ticks=false,
    ]
      \addplot+[mark=*, thick, blue] coordinates {{{coord_lat}}};
      \addlegendentry{{Latency (s)}}
    \end{{axis}}
    % Right axis: throughput
    \begin{{axis}}[
      width=0.85\textwidth, height=0.50\textwidth,
      xlabel={{Number of resumes ($N$)}},
      ylabel={{Throughput (res/s)}},
      axis y line*=right, axis x line=none,
      ymin=0,
      legend style={{at={{(0.98,0.98)}}, anchor=north east}},
      scaled x ticks=false,
    ]
      \addplot+[mark=square*, thick, red] coordinates {{{coord_thr}}};
      \addlegendentry{{Throughput (res/s)}}
    \end{{axis}}
  \end{{tikzpicture}}
  \caption{{Latency (left axis) and throughput (right axis) vs.\ number of
           resumes $N$, reranker ON, median of 3 runs.}}
  \label{{fig:latency-throughput}}
\end{{figure}}
"""

# ---------- Figure 2: peak memory vs N ----------
def fig_memory(rows):
    mem_on = median_series(rows, True, "peak_rss_mb")
    mem_off = median_series(rows, False, "peak_rss_mb")
    ns = sorted(set(mem_on) | set(mem_off))
    coord_on = " ".join(f"({n},{mem_on[n]:.0f})" for n in ns if n in mem_on)
    coord_off = " ".join(f"({n},{mem_off[n]:.0f})" for n in ns if n in mem_off)
    return rf"""
\begin{{figure}}[htbp]
  \centering
  \begin{{tikzpicture}}
    \begin{{axis}}[
      width=0.85\textwidth, height=0.50\textwidth,
      xlabel={{Number of resumes ($N$)}},
      ylabel={{Peak RSS (MB)}},
      grid=major, ymin=0,
      legend pos=south east,
      scaled x ticks=false,
    ]
      \addplot+[mark=*, thick, blue] coordinates {{{coord_on}}};
      \addlegendentry{{Reranker ON}}
      \addplot+[mark=square*, thick, orange] coordinates {{{coord_off}}};
      \addlegendentry{{Reranker OFF}}
    \end{{axis}}
  \end{{tikzpicture}}
  \caption{{Peak resident memory vs.\ number of resumes $N$, median of 3 runs.}}
  \label{{fig:memory-vs-n}}
\end{{figure}}
"""

# ---------- Figure 3: stage breakdown at N=100 ----------
def fig_stage_breakdown(rows, n_target=100):
    stages = [
        ("PDF extraction", "extract_s"),
        ("Preprocessing",  "preprocess_s"),
        ("SBERT encode",   "sbert_s"),
        ("Rerank (CE)",    "rerank_s"),
        ("RAKE",           "rake_s"),
        ("Email regex",    "email_s"),
    ]
    means = {}
    for label, col in stages:
        series = mean_series(rows, True, col)
        means[label] = series.get(n_target, 0.0)

    total = sum(means.values()) or 1.0
    pct   = {k: 100.0 * v / total for k, v in means.items()}

    # Horizontal bars — order doesn't matter, PGFPlots sorts by ytick coords
    coords_pct = " ".join(f"({pct[k]:.1f},{k})" for k in means)
    coords_s   = " ".join(f"({means[k]:.2f},{k})" for k in means)
    yticks     = ",".join(means.keys())

    return rf"""
\begin{{figure}}[htbp]
  \centering
  \begin{{tikzpicture}}
    \begin{{axis}}[
      xbar, xmin=0, xmax=70,
      width=0.85\textwidth, height=0.42\textwidth,
      xlabel={{Share of pipeline time (\%)}},
      ytick={{{yticks}}},
      yticklabels={{{yticks}}},
      y axis line style={{opacity=0}},
      tickwidth=0pt,
      enlarge y limits=0.12,
      nodes near coords,
      nodes near coords style={{font=\small}},
      bar width=14pt,
    ]
      \addplot+[fill=blue!55] coordinates {{{coords_pct}}};
    \end{{axis}}
  \end{{tikzpicture}}
  \caption{{Stage breakdown of pipeline time at $N={n_target}$ (reranker ON,
           mean of 3 runs). Total $\approx {total:.2f}$~s;
           percentages may not sum to 100 due to rounding.}}
  \label{{fig:stage-breakdown}}
\end{{figure}}

%% Optional companion table (same data) ------------------------------------
\begin{{table}}[htbp]
  \centering
  \caption{{Stage timings at $N={n_target}$ (reranker ON, mean of 3 runs).}}
  \label{{tab:stage-breakdown}}
  \begin{{tabular}}{{lrr}}
    \hline
    Stage            & Time (s) & Share (\%) \\ \hline
""" + "\n".join(
        f"    {k:<16} & {means[k]:>7.2f} & {pct[k]:>8.1f} \\\\"
        for k in means
    ) + rf"""
    \hline
    \textbf{{Total}} & \textbf{{{total:.2f}}} & \textbf{{100.0}} \\ \hline
  \end{{tabular}}
\end{{table}}
"""

def main():
    if not CSV.exists():
        raise SystemExit(f"{CSV} not found in {Path.cwd()}")
    rows = load(CSV)

    parts = [
        "% Auto-generated from e2.csv by make_figures.py\n",
        "% Preamble requirements:\n",
        "%   \\usepackage{pgfplots}\n",
        "%   \\pgfplotsset{compat=1.18}\n\n",
        fig_latency_throughput(rows),
        fig_memory(rows),
        fig_stage_breakdown(rows, n_target=100),
    ]
    OUT.write_text("".join(parts), encoding="utf-8")

    # Console summary
    print(f"✅ Wrote {OUT}")
    lat = median_series(rows, True, "total_s")
    thr = median_series(rows, True, "throughput_res_s")
    print("\nLatency & throughput (reranker ON, median):")
    for n in sorted(lat):
        print(f"  N={n:>4}  latency={lat[n]:7.2f}s  throughput={thr.get(n,0):5.2f} res/s")

    print("\nNote on N=250: one run had a reranker outlier (~1045 s vs ~62 s).")
    print("Median is used throughout so the outlier does not distort the plot.")

if __name__ == "__main__":
    main()