"""Scrub secrets from anything ppr stores or hands to an AI.

The raw local output log is left alone (it never leaves the phone). Everything that
travels — the error register, REPORT.md, the AI handoff — goes through here first.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit, urlunsplit

MASK = "«redacted»"

# Well-known credential shapes.
_TOKENS = re.compile(
    r"(?:ghp_|gho_|ghu_|ghs_|ghr_)[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}"
    r"|xai-[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{20,}"
    r"|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}"
    r"|(?i:bearer)\s+[A-Za-z0-9._~+/=-]{16,}"
)
# scheme://user:secret@host  -> scheme://host
_URL_USERINFO = re.compile(r"\b([a-zA-Z][a-zA-Z0-9+.-]*://)[^/\s:@]+(?::[^/\s@]*)?@")
_SECRET_NAME = r"[A-Za-z0-9_.-]*(?:token|secret|passw(?:or)?d|pwd|api[_-]?key|apikey|auth|credential|private[_-]?key)[A-Za-z0-9_.-]*"
# NAME=value / NAME: value   (env assignments, config lines)
_ASSIGN = re.compile(rf"(?i)\b({_SECRET_NAME})(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s'\";,]+)")
# --token value / --password=value / -p value is too ambiguous, so long flags only
_FLAG = re.compile(rf"(?i)(--{_SECRET_NAME})(=|\s+)(\"[^\"]*\"|'[^']*'|[^\s'\"]+)")


def redact_url(url: str | None) -> str | None:
    """Drop user:password@ from a URL (git remotes with embedded tokens)."""
    if not url:
        return url
    try:
        parts = urlsplit(url)
        if parts.username or parts.password:
            host = parts.hostname or ""
            if parts.port:
                host += f":{parts.port}"
            return urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))
    except ValueError:
        pass
    return _URL_USERINFO.sub(r"\1", url)


def redact_text(text: str | None) -> str | None:
    if not text:
        return text
    text = _URL_USERINFO.sub(r"\1", text)
    text = _FLAG.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}", text)
    text = _ASSIGN.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}", text)
    return _TOKENS.sub(MASK, text)


def redact_lines(lines):
    return [redact_text(line) for line in lines]
