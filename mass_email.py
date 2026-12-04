"""Browser-native mass email via Gmail compose URL + Google Calendar links."""
import urllib.parse
from typing import List, Dict, Optional

PLACEHOLDER_EMAIL = "placeholder@gmail.com"
MAX_BCC_PER_LINK = 25  # safe for ~2400 char URL limit


def get_emails_by_stage(full_results_df, stages: Dict[str, str], stage_filter: str) -> List[str]:
    """Return deduplicated emails for candidates in the given stage."""
    if full_results_df is None or getattr(full_results_df, "empty", True):
        return []
    if "Email" not in full_results_df.columns or "PDF Path" not in full_results_df.columns:
        return []

    emails = []
    seen = set()
    for _, row in full_results_df.iterrows():
        pdf_path = str(row.get("PDF Path", ""))
        candidate_stage = stages.get(pdf_path, "Screened")
        if candidate_stage != stage_filter:
            continue
        email = str(row.get("Email") or "").strip().lower()
        if not email or email == PLACEHOLDER_EMAIL or email in seen:
            continue
        seen.add(email)
        emails.append(email)
    return emails


def build_gmail_url(bcc_list: List[str], subject: str = "", body: str = "") -> str:
    """Build a Gmail compose URL with BCC recipients."""
    if not bcc_list:
        return ""
    bcc_str = ",".join(bcc_list)
    params = {
        "view": "cm",
        "fs": "1",
        "bcc": bcc_str,
    }
    if subject:
        params["su"] = subject
    if body:
        params["body"] = body
    return "https://mail.google.com/mail/?" + urllib.parse.urlencode(params)


def build_mailto_url(bcc_list: List[str], subject: str = "", body: str = "") -> str:
    """Build a mailto: URL as fallback (opens default email client)."""
    if not bcc_list:
        return ""
    bcc_str = ",".join(bcc_list)
    parts = [f"bcc={urllib.parse.quote(bcc_str)}"]
    if subject:
        parts.append(f"subject={urllib.parse.quote(subject)}")
    if body:
        parts.append(f"body={urllib.parse.quote(body)}")
    return "mailto:?" + "&".join(parts)


def chunk_recipients(emails: List[str], max_per_chunk: int = MAX_BCC_PER_LINK) -> List[List[str]]:
    """Split recipients into chunks that fit within URL length limits."""
    return [emails[i:i + max_per_chunk] for i in range(0, len(emails), max_per_chunk)]


def build_gcal_url(summary: str, start_dt, end_dt, details: str = "", location: str = "", email: str = "") -> str:
    """Build a Google Calendar event template URL."""
    fmt = "%Y%m%dT%H%M%S"
    dates = f"{start_dt.strftime(fmt)}/{end_dt.strftime(fmt)}"
    params = {
        "action": "TEMPLATE",
        "text": summary,
        "dates": dates,
        "details": details,
        "location": location,
    }
    if email:
        params["add"] = email
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(params)