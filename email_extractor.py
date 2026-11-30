"""email_extractor.py — Pure logic for extracting contact email from resume text.

No Gradio imports. Uses a conservative RFC-5322-ish regex plus light
de-obfuscation ("[at]", " (at) ", " dot "). Returns a placeholder when no
plausible email is found so downstream code never has to deal with None.
"""
from __future__ import annotations

import re
from typing import List, Optional

PLACEHOLDER_EMAIL = "placeholder@gmail.com"

# Conservative email pattern — avoids trailing punctuation and word edges.
_EMAIL_RE = re.compile(
    r"(?<![\w.+-])"
    r"[A-Za-z0-9._%+-]+"
    r"@"
    r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    r"(?![\w.-])"
)

# Junk TLDs / domains that are almost never a real applicant email.
_JUNK_DOMAINS = {
    "example.com", "example.org", "domain.com", "email.com",
    "yourdomain.com", "test.com", "sample.com",
}


def _deobfuscate(text: str) -> str:
    """Turn 'name [at] domain [dot] com' into 'name@domain.com'."""
    if not text:
        return ""
    s = text
    s = re.sub(r"\s*[\[\(\{]\s*at\s*[\]\)\}]\s*", "@", s, flags=re.I)
    s = re.sub(r"\s+at\s+", "@", s, flags=re.I)
    s = re.sub(r"\s*[\[\(\{]\s*dot\s*[\]\)\}]\s*", ".", s, flags=re.I)
    s = re.sub(r"\s+dot\s+", ".", s, flags=re.I)
    return s


def find_emails(raw_text: str) -> List[str]:
    """Return every plausible email in the text (deduped, lowercase)."""
    if not raw_text:
        return []
    text = _deobfuscate(raw_text)
    found: List[str] = []
    seen = set()
    for m in _EMAIL_RE.finditer(text):
        email = m.group(0).strip().strip(".,;:").lower()
        if not email or "@" not in email:
            continue
        domain = email.rsplit("@", 1)[1]
        if domain in _JUNK_DOMAINS:
            continue
        if email in seen:
            continue
        seen.add(email)
        found.append(email)
    return found


def pick_best_email(raw_text: str) -> str:
    """Return the first plausible email, else PLACEHOLDER_EMAIL."""
    emails = find_emails(raw_text)
    return emails[0] if emails else PLACEHOLDER_EMAIL


def extract_email_for_row(raw_text: Optional[str]) -> str:
    """Public single-value helper (used at screening time)."""
    return pick_best_email(raw_text or "")