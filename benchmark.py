"""benchmark.py — end-to-end performance harness."""
import gc, json, os, statistics, time
import psutil

from resume_screener import ResumeScreeningSystem
from resume_filter import clean_keywords
from callbacks import process_resumes  # optional, only for UI end-to-end


def _rss_mb():
    return psutil.Process(os.getpid()).memory_info().rss / 1024 / 1024


def _resolve_paths(paths):
    return [p for p in paths if p.lower().endswith((".pdf", ".docx"))]


def run_one(paths, jd_text, top_n, use_reranker, warm=True):
    """One timed run. Returns dict of stage timings + memory."""
    gc.collect()
    t0 = time.perf_counter()
    m0 = _rss_mb()

    system = ResumeScreeningSystem(top_n=top_n)   # loads models

    t_load = time.perf_counter() - t0
    m_load = _rss_mb()

    t = time.perf_counter()
    df = system.screen_resumes(paths, jd_text, use_reranker=use_reranker)
    t_run = time.perf_counter() - t

    from resume_screener import PERF
    m_peak = PERF["peak_rss_mb"]
    
    return {
        "n": len(paths),
        "reranker": use_reranker,
        "load_s": round(t_load, 3),
        "run_s": round(t_run, 3),
        "total_s": round(t_load + t_run, 3),
        "throughput_res_s": round(len(paths) / t_run, 2) if t_run else 0,
        "peak_rss_mb": round(PERF.get("peak_rss_mb", m_peak), 1),
        "extract_s":    round(PERF.get("pdf_extract_s", 0), 3),
        "preprocess_s": round(PERF.get("preprocess_s",  0), 3),
        "sbert_s":      round(PERF.get("sbert_s",       0), 3),
        "rerank_s":     round(PERF.get("rerank_s",      0), 3),
        "rake_s":       round(PERF.get("rake_s",        0), 3),
        "email_s":      round(PERF.get("email_s",       0), 3),
        "rows_returned": len(df),
    }


def benchmark(
    corpus_dir: str,
    jd_path: str,
    sizes=(10, 50, 100, 250, 500),
    reranker_modes=(True, False),
    repeats=3,
    out_csv: str = "benchmark_results.csv",
):
    all_files = sorted(_resolve_paths(
        [os.path.join(corpus_dir, f) for f in os.listdir(corpus_dir)]
    ))
    if not all_files:
        raise SystemExit(f"No PDF/DOCX files in {corpus_dir}")

    jd_text = ""
    from resume_screener import ResumeScreeningSystem
    jd_text = ResumeScreeningSystem().extract_text_from_file(jd_path)

    rows = []
    for n in sizes:
        if n > len(all_files):
            print(f"⚠️  corpus has {len(all_files)} files, skipping N={n}")
            continue
        for rerank in reranker_modes:
            times = []
            for r in range(repeats):
                gc.collect()
                print(f"→ N={n:>4}  rerank={rerank}  rep={r+1}/{repeats}")
                res = run_one(all_files[:n], jd_text, top_n=n, use_reranker=rerank)
                times.append(res)
                rows.append(res)
            # aggregate
            agg = {
                "n": n, "reranker": rerank, "repeats": repeats,
                "total_s_mean": round(statistics.mean(t["total_s"] for t in times), 3),
                "total_s_stdev": round(statistics.stdev(t["total_s"] for t in times) if len(times) > 1 else 0, 3),
                "throughput_mean": round(statistics.mean(t["throughput_res_s"] for t in times), 2),
                "peak_rss_mb": round(max(t["peak_rss_mb"] for t in times), 1),
            }
            print("  ", agg)
            rows.append({**agg, "_aggregate": True})

    import pandas as pd
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"\n✅ Wrote {out_csv}")
    return rows


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", required=True, help="folder with PDFs/DOCX")
    ap.add_argument("--jd", required=True, help="job description file")
    ap.add_argument("--sizes", default="10,50,100,250,500")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", default="benchmark_results.csv")
    a = ap.parse_args()
    benchmark(
        corpus_dir=a.corpus,
        jd_path=a.jd,
        sizes=[int(x) for x in a.sizes.split(",")],
        repeats=a.repeats,
        out_csv=a.out,
    )