"""tests/test_stress_500_resumes.py — system-level stress test.

Classification:
  Level:   system   (full pipeline, real models, end-to-end)
  Markers: system, slow

Generates 500 synthetic PDFs, runs the full screening pipeline, asserts
end-to-end latency, throughput, and peak RSS ceilings.

Thresholds are derived from empirical benchmark output (e2.csv):
  N=300 reranker=OFF → total ~64 s, ~5.45 docs/s, peak RSS ~1.1 GB
  N=300 reranker=ON  → total ~139 s, ~2.30 docs/s, peak RSS ~1.1 GB
Linear extrapolation to N=500 (per-doc work dominates once models load):
  N=500 reranker=OFF → expected ~100–120 s, ~5.5 docs/s
  N=500 reranker=ON  → expected ~225 s, ~2.3 docs/s
Ceilings below give ~2x headroom.

Overrides via env vars (no code edit needed on different hardware):
  STRESS_N_PDFS               default 500
  STRESS_USE_RERANKER         default "0"
  STRESS_LATENCY_MAX_S        default 240 (OFF) / 500 (ON)
  STRESS_THROUGHPUT_MIN_DPS   default 2.5 (OFF) / 1.0 (ON)
  STRESS_PEAK_RSS_MAX_MB      default 2000
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

pytestmark = [pytest.mark.system, pytest.mark.slow]


N_PDFS = int(os.environ.get("STRESS_N_PDFS", "500"))
USE_RERANKER = os.environ.get("STRESS_USE_RERANKER", "0") == "1"

if USE_RERANKER:
    _DEFAULT_LATENCY = 500.0
    _DEFAULT_THROUGHPUT = 1.0
else:
    _DEFAULT_LATENCY = 240.0
    _DEFAULT_THROUGHPUT = 2.5

LATENCY_MAX_S = float(os.environ.get("STRESS_LATENCY_MAX_S", _DEFAULT_LATENCY))
THROUGHPUT_MIN_DPS = float(
    os.environ.get("STRESS_THROUGHPUT_MIN_DPS", _DEFAULT_THROUGHPUT)
)
PEAK_RSS_MAX_MB = float(os.environ.get("STRESS_PEAK_RSS_MAX_MB", "2000"))


_TEMPLATES = [
    "Python developer with {n} years of experience in Django, Flask, and "
    "PostgreSQL. Led teams building REST APIs and data pipelines. Familiar "
    "with Docker, Kubernetes, AWS, and CI/CD. Contact user{n}@example.com.",

    "Data scientist specializing in machine learning, NLP, and statistical "
    "modeling. Worked with scikit-learn, PyTorch, TensorFlow. Deployed "
    "production models and ran A/B tests. Email: ds{n}@example.com.",

    "Full-stack engineer with React, Node.js, TypeScript, and GraphQL "
    "experience. Built SPA dashboards and microservices. Comfortable with "
    "testing, cloud infra, and code review. Reach me at fs{n}@example.com.",

    "DevOps engineer focused on Terraform, AWS, Kubernetes, and observability. "
    "Automated infra provisioning and reduced deploy times. Incident response "
    "and on-call experience. devops{n}@example.com.",

    "Backend engineer with Go, Rust, and distributed systems background. "
    "Designed event-driven systems, worked on scalability and latency. "
    "Interested in databases and storage engines. be{n}@example.com.",
]


def _generate_pdfs(target_dir: Path, n: int) -> list[str]:
    """Create n synthetic resume PDFs (~250 words each)."""
    import pymupdf as fitz

    target_dir.mkdir(parents=True, exist_ok=True)
    paths: list[str] = []
    for i in range(n):
        body = _TEMPLATES[i % len(_TEMPLATES)].format(n=i + 1)
        # Repeat body 2x → ~250 words, enough to trigger realistic SBERT/RAKE work.
        text = f"Candidate {i}\n\n" + (body + "\n\n") * 2

        path = target_dir / f"resume_{i:04d}.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
        doc.save(str(path))
        doc.close()
        paths.append(str(path))
    return paths


def _jd_text() -> str:
    return (
        "We are looking for a senior software engineer with strong Python "
        "experience, familiarity with cloud infrastructure, a track record "
        "of building scalable backend systems, and hands-on experience with "
        "modern ML tooling and data pipelines."
    )


def test_screen_500_resumes(tmp_path):
    """End-to-end stress: 500 resumes, assert latency / throughput / peak RSS."""
    from resume_screener import ResumeScreeningSystem, PERF

    # ---- Setup (not measured) ----
    pdfs = _generate_pdfs(tmp_path / "corpus", N_PDFS)
    assert len(pdfs) == N_PDFS, f"Generated only {len(pdfs)} / {N_PDFS} PDFs"
    jd = _jd_text()

    # ---- Measured run (model load is inside the measurement — realistic) ----
    t0 = time.perf_counter()
    # top_n = N_PDFS matches the benchmark's worst-case configuration
    # (all docs flow through the cross-encoder when reranker is ON).
    system = ResumeScreeningSystem(top_n=N_PDFS)
    df = system.screen_resumes(pdfs, jd, use_reranker=USE_RERANKER)
    latency_s = time.perf_counter() - t0

    # ---- Metrics ----
    rows = len(df)
    throughput_dps = rows / latency_s if latency_s > 0 else 0.0
    peak_rss_mb = float(PERF.get("peak_rss_mb", 0.0))

    # ---- Report (visible with pytest -s) ----
    print("\n===== STRESS TEST METRICS =====")
    print(f"  N PDFs:              {N_PDFS}")
    print(f"  Rows returned:       {rows}")
    print(f"  Reranker:            {'ON' if USE_RERANKER else 'OFF'}")
    print(f"  End-to-end latency:  {latency_s:.1f} s  (ceiling {LATENCY_MAX_S:.0f} s)")
    print(f"  Throughput:          {throughput_dps:.2f} docs/sec  "
          f"(floor {THROUGHPUT_MIN_DPS:.2f})")
    print(f"  Peak RSS:            {peak_rss_mb:.0f} MB  "
          f"(ceiling {PEAK_RSS_MAX_MB:.0f} MB)")
    print("  Stage timings:")
    for k in ("pdf_extract_s", "preprocess_s", "sbert_s",
              "rerank_s", "rake_s", "email_s"):
        print(f"    {k}: {PERF.get(k, 0)}")

    # ---- Correctness (must hold on any hardware) ----
    assert rows == N_PDFS, (
        f"Expected {N_PDFS} rows, got {rows}. "
        f"Some resumes failed extraction / were dropped."
    )
    assert "Initial Similarity Score" in df.columns
    assert not df["Initial Similarity Score"].isna().all(), "All scores NaN"

    # ---- Performance assertions (env-overridable) ----
    assert latency_s <= LATENCY_MAX_S, (
        f"Latency {latency_s:.1f} s > ceiling {LATENCY_MAX_S:.0f} s. "
        f"Override with STRESS_LATENCY_MAX_S if this hardware is expected slow."
    )
    assert throughput_dps >= THROUGHPUT_MIN_DPS, (
        f"Throughput {throughput_dps:.2f} docs/sec < floor "
        f"{THROUGHPUT_MIN_DPS:.2f} docs/sec. "
        f"Override with STRESS_THROUGHPUT_MIN_DPS."
    )
    assert peak_rss_mb <= PEAK_RSS_MAX_MB, (
        f"Peak RSS {peak_rss_mb:.0f} MB > ceiling {PEAK_RSS_MAX_MB:.0f} MB. "
        f"Possible memory leak. Override with STRESS_PEAK_RSS_MAX_MB."
    )