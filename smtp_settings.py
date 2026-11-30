"""smtp_settings.py — Persist SMTP credentials to a local JSON file.

No Gradio imports. File: ./data/smtp_config.json (chmod 0600 on POSIX).
Load order in email_sender: JSON file first, env vars as fallback/override.

Public API:
    load_config()            -> dict with keys: host, port, user, password,
                                                 from_name, use_tls, use_ssl
    save_config(cfg)         -> writes JSON + chmod 600
    config_from_env()        -> dict (env vars only)
    effective_config()       -> merged dict (file wins over env)
    is_configured(cfg)       -> bool
    mask_password(pw)        -> "••••••••"
"""
from __future__ import annotations

import json
import logging
import os
import stat
from pathlib import Path
from typing import Dict

logger = logging.getLogger(__name__)

DATA_DIR = Path(os.getcwd()) / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = DATA_DIR / "smtp_config.json"

DEFAULTS = {
    "host": "",
    "port": 587,
    "user": "",
    "password": "",
    "from_name": "",
    "use_tls": True,
    "use_ssl": False,
}


def config_from_env() -> Dict:
    """Return a dict built from SMTP_* env vars (with sensible defaults)."""
    return {
        "host": os.environ.get("SMTP_HOST", "").strip(),
        "port": int(os.environ.get("SMTP_PORT", "587")),
        "user": os.environ.get("SMTP_USER", "").strip(),
        "password": os.environ.get("SMTP_PASSWORD", ""),
        "from_name": os.environ.get("SMTP_FROM_NAME", "").strip(),
        "use_tls": os.environ.get("SMTP_USE_TLS", "1") == "1",
        "use_ssl": os.environ.get("SMTP_USE_SSL", "0") == "1",
    }


def load_config() -> Dict:
    """Read ./data/smtp_config.json. Returns {} if the file is missing/broken."""
    if not CONFIG_PATH.exists():
        return {}
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        # Normalize types
        out = dict(DEFAULTS)
        for k in DEFAULTS:
            if k in data:
                out[k] = data[k]
        out["port"] = int(out["port"]) if out["port"] else 587
        out["use_tls"] = bool(out["use_tls"])
        out["use_ssl"] = bool(out["use_ssl"])
        return out
    except Exception as e:
        logger.warning(f"Could not read {CONFIG_PATH}: {e}")
        return {}


def save_config(cfg: Dict) -> Dict:
    """Write cfg to CONFIG_PATH with 0600 perms on POSIX. Returns result dict."""
    try:
        merged = dict(DEFAULTS)
        for k in DEFAULTS:
            if k in cfg:
                merged[k] = cfg[k]
        merged["port"] = int(merged["port"]) if merged["port"] else 587
        merged["use_tls"] = bool(merged["use_tls"])
        merged["use_ssl"] = bool(merged["use_ssl"])
        merged["host"] = str(merged["host"]).strip()
        merged["user"] = str(merged["user"]).strip()
        merged["from_name"] = str(merged["from_name"]).strip()

        with CONFIG_PATH.open("w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2)
        try:
            os.chmod(CONFIG_PATH, stat.S_IRUSR | stat.S_IWUSR)  # 0600
        except Exception:
            pass
        return {"ok": True, "message": f"Saved to {CONFIG_PATH.name}"}
    except Exception as e:
        logger.exception("SMTP config save failed")
        return {"ok": False, "message": f"Could not save: {e}"}


def effective_config() -> Dict:
    """File wins; env vars fill in any gaps."""
    env = config_from_env()
    file = load_config()
    merged = dict(env)
    for k, v in file.items():
        if v or k in ("use_tls", "use_ssl", "port"):
            merged[k] = v
    return merged


def is_configured(cfg: Dict) -> bool:
    if not cfg:
        return False
    return bool(
        str(cfg.get("host", "")).strip()
        and str(cfg.get("user", "")).strip()
        and str(cfg.get("password", ""))
    )


def mask_password(pw: str) -> str:
    return "•" * min(16, len(pw or "")) if pw else ""