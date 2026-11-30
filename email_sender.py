"""email_sender.py — SMTP sending for mass-email campaigns.

Config resolution (highest priority last):
    1. Environment variables SMTP_*
    2. ./data/smtp_config.json (saved via the ⚙️ SMTP Settings dialog)

No Gradio imports.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr
from typing import Dict, Iterable, List, Optional

from smtp_settings import effective_config, is_configured

logger = logging.getLogger(__name__)

PLACEHOLDER_EMAIL = "placeholder@gmail.com"


@dataclass
class EmailCampaign:
    subject: str
    body: str
    to_emails: List[str]
    cc: List[str] = field(default_factory=list)
    reply_to: Optional[str] = None
    dry_run: bool = False


@dataclass
class SendResult:
    sent: int = 0
    skipped: int = 0
    failed: List[Dict[str, str]] = field(default_factory=list)
    log: List[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [f"✅ Sent: {self.sent}",
                 f"⏭ Skipped: {self.skipped}",
                 f"❌ Failed: {len(self.failed)}"]
        for entry in self.log:
            lines.append(f"• {entry}")
        for f in self.failed:
            lines.append(f"❌ {f['email']}: {f['error']}")
        return "\n".join(lines)


def _smtp_config() -> Dict:
    """Read merged file + env config."""
    return effective_config()


def smtp_configured() -> bool:
    return is_configured(_smtp_config())


def _build_message(cfg: Dict, campaign: EmailCampaign,
                   to_addr: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = campaign.subject
    from_addr = cfg.get("user") or "no-reply@localhost"
    if cfg.get("from_name"):
        msg["From"] = formataddr((str(cfg["from_name"]), str(from_addr)))
    else:
        msg["From"] = str(from_addr)
    msg["To"] = to_addr
    if campaign.cc:
        msg["Cc"] = ", ".join(campaign.cc)
    if campaign.reply_to:
        msg["Reply-To"] = campaign.reply_to
    msg.set_content(campaign.body)
    return msg


def send_campaign(campaign: EmailCampaign,
                  skip_placeholder: bool = True) -> SendResult:
    result = SendResult()

    if not campaign.to_emails:
        result.log.append("No recipients selected.")
        return result
    if not campaign.subject.strip():
        result.log.append("Missing subject — aborting.")
        return result

    cfg = _smtp_config()

    if campaign.dry_run:
        for addr in campaign.to_emails:
            if skip_placeholder and addr.lower() == PLACEHOLDER_EMAIL:
                result.skipped += 1
                result.log.append(f"DRY-RUN skip placeholder: {addr}")
                continue
            result.sent += 1
            result.log.append(f"DRY-RUN would send → {addr}")
        return result

    if not is_configured(cfg):
        result.log.append(
            "SMTP not configured. Click **⚙️ SMTP Settings** to fill in "
            "host/user/password, or set the SMTP_* environment variables."
        )
        return result

    context = ssl.create_default_context()
    try:
        if cfg.get("use_ssl"):
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                cfg["host"], int(cfg["port"]), context=context, timeout=30,
            )
        else:
            server = smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=30)
            if cfg.get("use_tls"):
                server.starttls(context=context)
        server.login(str(cfg["user"]), str(cfg["password"]))
    except Exception as e:
        logger.exception("SMTP login failed")
        result.log.append(f"SMTP connection/login failed: {e}")
        return result

    try:
        for addr in campaign.to_emails:
            addr = addr.strip()
            if not addr or "@" not in addr:
                result.failed.append({"email": addr, "error": "invalid address"})
                continue
            if skip_placeholder and addr.lower() == PLACEHOLDER_EMAIL:
                result.skipped += 1
                continue
            try:
                msg = _build_message(cfg, campaign, addr)
                server.send_message(msg)
                result.sent += 1
            except Exception as e:
                result.failed.append({"email": addr, "error": str(e)})
    finally:
        try:
            server.quit()
        except Exception:
            pass

    result.log.insert(0, f"Sent via {cfg['host']}:{cfg['port']}")
    return result


def recipients_from_df(df, ratings: Dict[str, int],
                       stages: Dict[str, str],
                       *,
                       min_rating: int = 1,
                       max_rating: int = 10,
                       stages_in: Optional[Iterable[str]] = None,
                       require_stages: bool = True) -> List[str]:
    """Same as before — unchanged."""
    if df is None or getattr(df, "empty", True):
        return []

    ratings = ratings or {}
    stages = stages or {}
    stage_set = set(stages_in) if (require_stages and stages_in) else None

    out: List[str] = []
    seen = set()
    for _, row in df.iterrows():
        pdf_path = str(row.get("PDF Path", ""))
        rating = int(ratings.get(pdf_path, 1))
        stage = stages.get(pdf_path, "Screened")

        if not (min_rating <= rating <= max_rating):
            continue
        if stage_set is not None and stage not in stage_set:
            continue

        email = str(row.get("Email") or PLACEHOLDER_EMAIL).strip().lower()
        if email in seen:
            continue
        seen.add(email)
        out.append(email)
    return out