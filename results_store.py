"""results_store.py — SQLCipher-encrypted SQLite persistence for screening results.

Encryption is enabled by issuing `PRAGMA key` as the FIRST statement on
each connection. This encrypts the database at rest with AES-256,
satisfying NIST SP 800-111 (data-at-rest) and ISO 27001 A.10.1.

No Gradio imports.
"""
from __future__ import annotations

import io
import json
import logging
import os
import shutil
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

# SQLCipher DB-API 2.0 driver (drop-in replacement for stdlib sqlite3)
from sqlcipher3 import dbapi2 as sqlcipher

from crypto_key import get_db_key

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.getcwd()) / "data"
RUNS_DIR = DATA_DIR / "runs"
DB_PATH = DATA_DIR / "results.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)
RUNS_DIR.mkdir(parents=True, exist_ok=True)

_DB_KEY = get_db_key()


@contextmanager
def _connect():
    """Open an encrypted SQLCipher connection.

    `PRAGMA key` MUST be the first statement on the connection — otherwise
    SQLCipher treats the file as plaintext SQLite and the key has no effect.

    Note: `sqlcipher3` does not accept a `key=` keyword on `connect()`
    (that was a feature of a different fork). We pass it via PRAGMA,
    which is the documented, portable way.
    """
    conn = sqlcipher.connect(
        str(DB_PATH),
        timeout=10.0,
        check_same_thread=False,
    )
    # Escape single quotes in the key (PRAGMA doesn't support placeholders).
    safe_key = _DB_KEY.replace("'", "''")
    conn.execute(f"PRAGMA key = '{safe_key}'")
    # After the key, apply compatibility + WAL + FKs.
    conn.execute("PRAGMA cipher_compatibility = 4")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _init_db() -> None:
    with _connect() as conn:
        conn.execute("""
                     CREATE TABLE IF NOT EXISTS screenings
                     (
                         id INTEGER PRIMARY KEY AUTOINCREMENT,
                         name TEXT NOT NULL UNIQUE,
                         created_at TEXT NOT NULL,
                         summary TEXT,
                         results_json TEXT NOT NULL,
                         full_keywords_json TEXT,
                         processed_texts_json TEXT,
                         ratings_json TEXT,
                         stages_json TEXT,
                         emails_json TEXT,
                         folder_path TEXT
                     )
                     """)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(screenings)")}
        if "stages_json" not in cols:
            conn.execute("ALTER TABLE screenings ADD COLUMN stages_json TEXT")
            logger.info("Migrated screenings table: added stages_json column.")
        if "emails_json" not in cols:
            conn.execute("ALTER TABLE screenings ADD COLUMN emails_json TEXT")
            logger.info("Migrated screenings table: added emails_json column.")


_init_db()


def list_runs() -> List[Dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, name, created_at, results_json FROM screenings "
            "ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for rid, name, created_at, results_json in rows:
        try:
            n = len(json.loads(results_json))
        except Exception:
            n = 0
        out.append({"id": rid, "name": name,
                    "created_at": created_at, "n_candidates": n})
    return out


def save_run(name: str, full_results_df: pd.DataFrame,
             ratings: Dict[str, int], summary: str,
             stages: Optional[Dict[str, str]] = None,
             emails: Optional[Dict[str, str]] = None) -> Dict:
    name = (name or "").strip()
    if not name:
        return {"ok": False, "id": None, "message": "Please enter a name."}
    if full_results_df is None or full_results_df.empty:
        return {"ok": False, "id": None, "message": "Nothing to save."}

    run_uuid = uuid.uuid4().hex
    folder = RUNS_DIR / run_uuid
    folder.mkdir(parents=True, exist_ok=True)

    df = full_results_df.copy()
    path_to_new: Dict[str, str] = {}
    for i in range(len(df)):
        src = str(df.at[i, "PDF Path"])
        if src in path_to_new:
            df.at[i, "PDF Path"] = path_to_new[src]
            continue
        src_path = Path(src)
        if not src_path.exists():
            path_to_new[src] = src
            continue
        dest = folder / src_path.name
        if dest.exists():
            dest = folder / f"{i}_{src_path.name}"
        try:
            shutil.copyfile(src_path, dest)
            path_to_new[src] = str(dest)
            df.at[i, "PDF Path"] = str(dest)
        except Exception as e:
            logger.warning(f"Could not copy {src}: {e}")
            path_to_new[src] = src

    try:
        results_json = df.to_json(orient="records")
    except Exception as e:
        shutil.rmtree(folder, ignore_errors=True)
        return {"ok": False, "id": None, "message": f"Serialization error: {e}"}

    full_keywords_json = json.dumps(full_results_df.attrs.get("full_keywords", []))
    processed_texts_json = json.dumps(full_results_df.attrs.get("processed_texts", []))

    remapped_ratings: Dict[str, int] = {}
    for old_path, value in (ratings or {}).items():
        new_path = path_to_new.get(str(old_path), str(old_path))
        remapped_ratings[new_path] = value
    ratings_json = json.dumps(remapped_ratings)

    remapped_stages: Dict[str, str] = {}
    for old_path, value in (stages or {}).items():
        new_path = path_to_new.get(str(old_path), str(old_path))
        remapped_stages[new_path] = value
    stages_json = json.dumps(remapped_stages)

    remapped_emails: Dict[str, str] = {}
    for old_path, value in (emails or {}).items():
        new_path = path_to_new.get(str(old_path), str(old_path))
        remapped_emails[new_path] = value
    emails_json = json.dumps(remapped_emails)

    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    try:
        with _connect() as conn:
            existing = conn.execute(
                "SELECT id, folder_path FROM screenings WHERE name = ?", (name,)
            ).fetchone()
            if existing:
                old_id, old_folder = existing
                conn.execute("DELETE FROM screenings WHERE id = ?", (old_id,))
                if old_folder and Path(old_folder).exists():
                    shutil.rmtree(old_folder, ignore_errors=True)

            cur = conn.execute(
                """INSERT INTO screenings
                   (name, created_at, summary, results_json,
                    full_keywords_json, processed_texts_json,
                    ratings_json, stages_json, emails_json, folder_path)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, created_at, summary or "", results_json,
                 full_keywords_json, processed_texts_json,
                 ratings_json, stages_json, emails_json, str(folder)),
            )
            new_id = cur.lastrowid
    except Exception as e:
        logger.exception("DB save failed")
        shutil.rmtree(folder, ignore_errors=True)
        return {"ok": False, "id": None, "message": f"DB error: {e}"}

    return {"ok": True, "id": new_id,
            "message": f"Saved '{name}' ({len(df)} candidates)."}


def load_run(run_id: int) -> Optional[Dict]:
    with _connect() as conn:
        row = conn.execute(
            """SELECT id, name, created_at, summary, results_json,
                      full_keywords_json, processed_texts_json,
                      ratings_json, stages_json, emails_json
               FROM screenings WHERE id = ?""", (run_id,)
        ).fetchone()
    if row is None:
        return None

    (rid, name, created_at, summary, results_json,
     fk_json, pt_json, ratings_json, stages_json, emails_json) = row

    try:
        df = pd.read_json(io.StringIO(results_json), orient="records")
    except Exception as e:
        logger.error(f"Could not parse results JSON: {e}")
        return None

    df.attrs["full_keywords"] = json.loads(fk_json) if fk_json else []
    df.attrs["processed_texts"] = json.loads(pt_json) if pt_json else []
    try:
        ratings = json.loads(ratings_json) if ratings_json else {}
    except Exception:
        ratings = {}
    try:
        stages = json.loads(stages_json) if stages_json else {}
    except Exception:
        stages = {}
    try:
        emails = json.loads(emails_json) if emails_json else {}
    except Exception:
        emails = {}

    return {"id": rid, "name": name, "created_at": created_at,
            "summary": summary or "", "results_df": df,
            "ratings": ratings, "stages": stages, "emails": emails}


def delete_run(run_id: int) -> Dict:
    with _connect() as conn:
        row = conn.execute(
            "SELECT folder_path FROM screenings WHERE id = ?", (run_id,)
        ).fetchone()
        if row is None:
            return {"ok": False, "message": "Run not found."}
        conn.execute("DELETE FROM screenings WHERE id = ?", (run_id,))
    folder = row[0]
    if folder and Path(folder).exists():
        shutil.rmtree(folder, ignore_errors=True)
    return {"ok": True, "message": "Deleted."}