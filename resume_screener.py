# requirements.txt
"""
gradio
sentence-transformers
transformers
torch
PyPDF2
pdfplumber
python-docx
nltk
rake-nltk
scikit-learn
pandas
numpy
psutil
"""
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import List, Dict

import docx
import nltk
import numpy as np
import pandas as pd
import pdfplumber
import psutil
import torch
from rake_nltk import Rake
from sentence_transformers import SentenceTransformer, CrossEncoder
from sklearn.metrics.pairwise import cosine_similarity

from email_extractor import extract_email_for_row

# Download required NLTK data
nltk.download('stopwords')
nltk.download('wordnet')
nltk.download('omw-1.4')
nltk.download('punkt')
nltk.download('punkt_tab')

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Performance instrumentation
# --------------------------------------------------------------------------- #
# `PERF` is rewritten at the start of every screen_resumes() call and filled
# with per-stage timings + memory deltas. Import it after a run to collect
# numbers for benchmarks / the SRS report:
#
#     from resume_screener import PERF
#     df = system.screen_resumes(paths, jd)
#     print(PERF["total_s"], PERF["peak_rss_mb"])
#
# Keys (all floats unless noted):
#   n_resumes, n_processed               — int counts
#   total_s                              — wall clock of screen_resumes()
#   pdf_extract_s, preprocess_s          — inside process_resume_files()
#   sbert_s                              — Sentence-BERT encode (resumes)
#   rerank_s                             — CrossEncoder predict (top_n)
#   rake_s                               — RAKE keyword extraction
#   email_s                              — email regex extraction
#   rss_start_mb, rss_end_mb             — RSS at start/end of run
#   peak_rss_mb                          — max RSS sampled *during* this run
#                                          (cross-platform: psutil only)
#   peak_vram_mb                         — CUDA peak (0 on CPU)
#   device, top_n, use_reranker          — config for reproducibility
#
# Note: peak_rss_mb is sampled between stages (5 points) — cheap, portable,
# and reflects the memory footprint of *this* screening run, not the whole
# Python process (which would include the Gradio UI and stale caches).
# --------------------------------------------------------------------------- #
PERF: Dict[str, float] = {}

# Fixed batch size so SBERT / CrossEncoder timings are comparable across runs.
_BATCH_SIZE = 32


def _rss_mb() -> float:
    """Current resident set size of this process, in MB (cross-platform)."""
    return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)


def _sample_peak(current_peak: float) -> float:
    """Return max(current_peak, current RSS). Call between stages."""
    return max(current_peak, _rss_mb())


def _gpu_peak_mb() -> float:
    """Peak CUDA memory allocated since last reset, in MB (0 if no CUDA)."""
    if torch.cuda.is_available():
        return torch.cuda.max_memory_allocated() / (1024 * 1024)
    return 0.0


def _reset_gpu_peak() -> None:
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()


class ResumeScreeningSystem:
    def __init__(self,
                 sentence_model_name: str = 'all-MiniLM-L6-v2',
                 cross_encoder_model_name: str = 'cross-encoder/ms-marco-MiniLM-L-12-v2',
                 top_n: int = 100,
                 device: str = 'cpu'):
        self.device = device if torch.cuda.is_available() and device == 'cuda' else 'cpu'
        logger.info(f"Using device: {self.device}")

        self.sentence_model = SentenceTransformer(sentence_model_name, device=self.device)
        self.cross_encoder = CrossEncoder(cross_encoder_model_name, device=self.device)
        self.top_n = top_n
        self.rake = Rake()

        self.stopwords = set(nltk.corpus.stopwords.words('english'))
        self.lemmatizer = nltk.stem.WordNetLemmatizer()

        self.results = None

    # ------------------------------------------------------------------ #
    # Extraction / preprocessing (both instrumented per-file & aggregated)
    # ------------------------------------------------------------------ #
    def extract_text_from_pdf(self, pdf_path: str) -> str:
        try:
            text = ""
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting text from {pdf_path}: {e}")
            return ""

    def extract_text_from_file(self, file_path: str) -> str:
        try:
            lower = file_path.lower()
            if lower.endswith(".pdf"):
                return self.extract_text_from_pdf(file_path)
            elif lower.endswith(".docx"):
                document = docx.Document(file_path)
                return "\n".join(p.text for p in document.paragraphs).strip()
            elif lower.endswith(".doc"):
                logger.warning(f"Legacy .doc not supported (please save as .docx): {file_path}")
                return ""
            else:
                logger.warning(f"Unsupported file type: {file_path}")
                return ""
        except Exception as e:
            logger.error(f"Error extracting text from {file_path}: {e}")
            return ""

    def preprocess_text(self, text: str) -> str:
        text = text.lower()
        text = re.sub(r'[^a-zA-Z0-9\s]', ' ', text)
        tokens = nltk.word_tokenize(text)
        processed_tokens = []
        for token in tokens:
            if token not in self.stopwords and len(token) > 2:
                lemma = self.lemmatizer.lemmatize(token)
                processed_tokens.append(lemma)
        logger.debug(f"preprocess_text → {len(processed_tokens)} tokens")
        return ' '.join(processed_tokens)

    def process_resume_files(self, file_paths: List[str]) -> Dict:
        resume_data: Dict[str, Dict] = {}
        if not file_paths:
            raise ValueError("No resume files provided")

        logger.info(f"Processing {len(file_paths)} resume files")
        t_extract = 0.0
        t_preprocess = 0.0

        for path in file_paths:
            try:
                pdf_path = Path(path)

                t0 = time.perf_counter()
                raw_text = self.extract_text_from_file(str(pdf_path))
                t_extract += time.perf_counter() - t0

                if not raw_text:
                    logger.warning(f"Empty text extracted, skipping: {pdf_path.name}")
                    continue

                t1 = time.perf_counter()
                processed_text = self.preprocess_text(raw_text)
                t_preprocess += time.perf_counter() - t1

                resume_data[str(pdf_path)] = {
                    'filename': pdf_path.name,
                    'raw_text': raw_text,
                    'processed_text': processed_text,
                }
                logger.info(f"Processed: {pdf_path.name}")
            except Exception as e:
                logger.error(f"Error processing {path}: {e}")
                continue

        PERF["pdf_extract_s"] = round(t_extract, 4)
        PERF["preprocess_s"] = round(t_preprocess, 4)
        return resume_data

    # ------------------------------------------------------------------ #
    # Embeddings / keywords
    # ------------------------------------------------------------------ #
    def compute_embeddings(self, texts: List[str]) -> np.ndarray:
        # Fixed batch_size → comparable timings across runs.
        return self.sentence_model.encode(
            texts, batch_size=_BATCH_SIZE, convert_to_tensor=False
        )

    def extract_keywords(self, text: str, top_k: int = 30) -> List[str]:
        try:
            self.rake.extract_keywords_from_text(text)
            keywords = self.rake.get_ranked_phrases()[:top_k]
            return keywords or []
        except Exception as e:
            logger.warning(f"RAKE keyword extraction failed (non-fatal): {e}")
            return []

    # ------------------------------------------------------------------ #
    # Main pipeline
    # ------------------------------------------------------------------ #
    def screen_resumes(self, resume_files: List[str], job_description: str,
                       use_reranker: bool = True) -> pd.DataFrame:
        # --- reset PERF & GPU peak for this run -----------------------
        PERF.clear()
        _reset_gpu_peak()
        t_run_start = time.perf_counter()
        rss_start = _rss_mb()
        peak = rss_start  # running peak, sampled between stages

        PERF["device"] = self.device
        PERF["top_n"] = int(self.top_n)
        PERF["use_reranker"] = bool(use_reranker)
        PERF["n_resumes"] = int(len(resume_files or []))
        PERF["rss_start_mb"] = round(rss_start, 1)

        logger.info(f"Starting resume screening process... (reranker={'ON' if use_reranker else 'OFF'})")

        # --- Stage 1: extraction + preprocessing ----------------------
        resume_data = self.process_resume_files(resume_files)
        if not resume_data:
            raise ValueError("No resumes could be processed successfully")
        PERF["n_processed"] = int(len(resume_data))
        peak = _sample_peak(peak)

        processed_jd = self.preprocess_text(job_description)
        logger.info(f"Processed job description: {len(processed_jd)} characters")

        # --- Stage 2: SBERT embeddings --------------------------------
        t_sbert = time.perf_counter()
        resume_texts = [data['processed_text'] for data in resume_data.values()]
        resume_embeddings = self.compute_embeddings(resume_texts)
        jd_embedding = self.compute_embeddings([processed_jd])[0]
        PERF["sbert_s"] = round(time.perf_counter() - t_sbert, 4)
        logger.info("Time taken to screen all resumes --- %s seconds ---" % PERF["sbert_s"])
        peak = _sample_peak(peak)

        # --- Cosine similarity (trivial, no timer needed) -------------
        similarities = cosine_similarity(
            resume_embeddings, jd_embedding.reshape(1, -1)
        ).flatten()

        results = []
        for (pdf_path, data), similarity in zip(resume_data.items(), similarities):
            results.append({
                'pdf_path': pdf_path,
                'filename': data['filename'],
                'initial_similarity': float(similarity),
                'raw_text': data['raw_text'],
                'processed_text': data['processed_text'],
            })

        results.sort(key=lambda x: x['initial_similarity'], reverse=True)
        top_results = results[:self.top_n]

        # --- Stage 3: Cross-encoder rerank ----------------------------
        if use_reranker:
            logger.info(f"Selected top {len(top_results)} candidates for Cross-Encoder reranking")
            t_rerank = time.perf_counter()
            if top_results:
                pairs = [(job_description, r['raw_text']) for r in top_results]
                cross_scores = self.cross_encoder.predict(pairs, batch_size=_BATCH_SIZE)
                for result, score in zip(top_results, cross_scores):
                    result['cross_encoder_score'] = float(score)
                top_results.sort(key=lambda x: x['cross_encoder_score'], reverse=True)
            PERF["rerank_s"] = round(time.perf_counter() - t_rerank, 4)
            logger.info("Time taken to re-rank using cross encoder BERT --- %s seconds ---"
                        % PERF["rerank_s"])
        else:
            logger.info("Reranker OFF — using Sentence-BERT similarity only.")
            for r in top_results:
                r['cross_encoder_score'] = None
            PERF["rerank_s"] = 0.0
        peak = _sample_peak(peak)

        # --- Stage 4: RAKE keyword extraction -------------------------
        t_rake = time.perf_counter()
        for result in top_results:
            result['keywords'] = self.extract_keywords(result['raw_text'])
            if use_reranker and result['cross_encoder_score'] is not None:
                score = result['cross_encoder_score']
                if score >= 0.7:
                    result['category'] = 'Strong Match'
                elif score >= 0.4:
                    result['category'] = 'Partial Match'
                else:
                    result['category'] = 'Weak Match'
            else:
                result['category'] = 'N/A (Reranker OFF)'
        PERF["rake_s"] = round(time.perf_counter() - t_rake, 4)
        peak = _sample_peak(peak)

        # --- Stage 5: email extraction + row assembly -----------------
        t_email = time.perf_counter()
        rows = []
        full_keyword_lists = []
        full_processed_texts = []
        for i, r in enumerate(top_results):
            email = extract_email_for_row(r.get('raw_text', ''))
            rows.append({
                'row_id': i,
                'Candidate Name': r['filename'].replace('.pdf', '').replace('.docx', ''),
                'Email': email,
                'Initial Similarity Score': r.get('initial_similarity', 0),
                'Final Cross-Encoder Score': (
                    r.get('cross_encoder_score')
                    if r.get('cross_encoder_score') is not None
                    else float('nan')
                ),
                'Category': r.get('category', 'Not Processed'),
                'Extracted Keywords': ', '.join(r.get('keywords', [])[:5]),
                'PDF Path': r['pdf_path'],
            })
            full_keyword_lists.append(list(r.get('keywords', [])))
            full_processed_texts.append(r.get('processed_text', ''))
        PERF["email_s"] = round(time.perf_counter() - t_email, 4)
        peak = _sample_peak(peak)

        # --- Assemble results ----------------------------------------
        self.results = pd.DataFrame(rows)
        self.results.attrs['full_keywords'] = full_keyword_lists
        self.results.attrs['processed_texts'] = full_processed_texts
        peak = _sample_peak(peak)

        # --- Close out PERF ------------------------------------------
        PERF["total_s"] = round(time.perf_counter() - t_run_start, 4)
        PERF["rss_end_mb"] = round(_rss_mb(), 1)
        PERF["peak_rss_mb"] = round(peak, 1)
        PERF["peak_vram_mb"] = round(_gpu_peak_mb(), 1)

        logger.info(
            "PERF total=%.2fs  extract=%.2fs  preprocess=%.2fs  sbert=%.2fs  "
            "rerank=%.2fs  rake=%.2fs  email=%.2fs  "
            "peak_rss=%.1fMB  peak_vram=%.1fMB  (n=%d, rerank=%s)",
            PERF["total_s"], PERF["pdf_extract_s"], PERF["preprocess_s"],
            PERF["sbert_s"], PERF["rerank_s"], PERF["rake_s"], PERF["email_s"],
            PERF["peak_rss_mb"], PERF["peak_vram_mb"], PERF["n_processed"],
            "ON" if use_reranker else "OFF",
        )
        logger.info(f"Screening complete. Found {len(self.results)} candidates.")
        return self.results