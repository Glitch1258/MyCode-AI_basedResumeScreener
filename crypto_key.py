"""crypto_key.py — Centralised SQLCipher encryption key loading.

The key is NEVER hard-coded. Load order:
  1. Environment variable  SQLCIPHER_DB_KEY  (recommended for Docker/CI)
  2. File                  ./data/.db_key    (chmod 0600, git-ignored)

If neither is present, a random key is generated and written to the key file
with 0600 permissions on first run.
"""
from __future__ import annotations

import logging
import os
import secrets
import stat
from pathlib import Path

logger = logging.getLogger(__name__)

_DATA_DIR = Path(os.getcwd()) / "data"
_KEY_FILE = _DATA_DIR / ".db_key"
_ENV_VAR = "SQLCIPHER_DB_KEY"


def _secure_write(path: Path, content: str) -> None:
    """Write `content` to `path` with 0600 permissions (owner read/write only)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(str(path), flags, 0o600)
    try:
        os.write(fd, content.encode("utf-8"))
    finally:
        os.close(fd)
    try:
        os.chmod(str(path), stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def get_db_key() -> str:
    """Return the SQLCipher key, creating one on first run if necessary."""
    # 1. Environment variable — strip BEFORE checking so whitespace-only
    #    values don't silently return an empty key.
    env_key = (os.environ.get(_ENV_VAR) or "").strip()
    if env_key:
        logger.info("Using SQLCipher key from environment variable %s", _ENV_VAR)
        return env_key

    # 2. Key file on disk
    if _KEY_FILE.exists():
        try:
            key = _KEY_FILE.read_text(encoding="utf-8").strip()
            if key:
                logger.info("Using SQLCipher key from %s", _KEY_FILE)
                return key
            logger.warning(
                "Key file %s exists but is empty — will try to regenerate.", _KEY_FILE
            )
        except OSError as e:
            logger.warning("Could not read key file %s: %s", _KEY_FILE, e)

    # 3. Generate a new random key (64 hex chars = 32 bytes of entropy)
    new_key = secrets.token_hex(32)
    try:
        _secure_write(_KEY_FILE, new_key)
        logger.warning(
            "Generated NEW SQLCipher key and wrote it to %s. "
            "BACK THIS FILE UP — losing it means the database is unrecoverable. "
            "For production, set %s instead.",
            _KEY_FILE, _ENV_VAR,
        )
    except FileExistsError:
        # Another process created it between our check and write — read it.
        try:
            existing = _KEY_FILE.read_text(encoding="utf-8").strip()
        except OSError as e:
            raise RuntimeError(f"SQLCipher key file race and read failed: {e}") from e
        if not existing:
            raise RuntimeError(
                f"Key file {_KEY_FILE} exists but is empty (likely a crash "
                f"during creation). Delete it and re-run to generate a new key, "
                f"or set {_ENV_VAR} explicitly."
            )
        return existing
    except OSError as e:
        raise RuntimeError(
            f"Could not persist SQLCipher key. Set {_ENV_VAR} explicitly."
        ) from e

    return new_key