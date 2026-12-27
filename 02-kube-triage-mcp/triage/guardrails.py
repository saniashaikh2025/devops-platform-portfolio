"""Rules for what may leave the cluster through a tool answer."""

import re

MASK = "[REDACTED]"
MAX_LOG_CHARS = 4000

_PATTERNS = [
    # A whole private key block, or its start if the end was cut off.
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
        ),
        MASK,
    ),
    # user:password@host in a connection string.
    (re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]*:)[^\s@]+(@)", re.I), rf"\1{MASK}\2"),
    (re.compile(r"\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}", re.I), rf"\1 {MASK}"),
    # password=..., "api_key": "...", DB_TOKEN: ...
    (
        re.compile(
            r"([\w-]*(?:password|passwd|secret|token|api[_-]?key|access[_-]?key)[\w-]*[\"']?\s*[=:]\s*)"
            r"(\"[^\"]*\"|'[^']*'|[^\s,;}\"']+)",
            re.I,
        ),
        rf"\1{MASK}",
    ),
    (re.compile(r"\beyJ[\w-]{8,}\.[\w-]+\.[\w-]*"), MASK),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), MASK),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), MASK),
]


def redact(text: str) -> str:
    """Mask common credential formats."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def safe_log(text: str) -> str:
    """Redact first, then keep the newest part, so a cut can never expose half a secret."""
    text = redact(text)
    if len(text) <= MAX_LOG_CHARS:
        return text
    return "[older lines removed]\n" + text[-MAX_LOG_CHARS:]
