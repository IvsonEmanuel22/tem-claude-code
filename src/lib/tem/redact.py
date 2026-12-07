"""Mask secrets in any text a script or hook prints."""

import re

_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[abprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"),  # JWT
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{12,}"),
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
    re.compile(r"(?<=://)[^/\s:@]*:[^/\s@]+(?=@)"),  # user:password (or :password) in a URL
    re.compile(r"(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"),
    re.compile(r"npm_[A-Za-z0-9]{30,}"),
    re.compile(r"glpat-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"ya29\.[A-Za-z0-9_\-]{20,}"),
]
# "a senha é X1y2": only when the word after looks like a password (has a digit or a symbol).
_SPOKEN = re.compile(r"(?i)\b((?:senha|password)\s+(?:é|eh|is)\s+)(?=\S*[\d@#$%!&*])\S{4,}")
# KEY=value / "key": "value" where the key name looks sensitive.
_ASSIGN = re.compile(
    r"(?i)([\"']?[\w.\-]{0,40}(?:token|secret|password|passwd|pwd|senha|chave|api[_-]?key|apikey|private[_-]?key"
    r"|access[_-]?key|auth|credential)[\w.\-]{0,40}[\"']?\s*[:=]\s*(?:(?:bearer|basic|token)\s+)?)"
    r"(?:([\"'])(?:(?!\2)[^\n]){4,}(?=\2)|([\"']?)[^\s\"',}]{4,})"  # a quoted value goes whole, spaces included
)
MASK = "«redacted»"


def redact(text: str) -> str:
    if not text:
        return text
    out = text
    for pattern in _PATTERNS:  # first: masking "Bearer" as a value would leave the token behind
        out = pattern.sub(MASK, out)
    out = _SPOKEN.sub(lambda m: m.group(1) + MASK, out)
    return _ASSIGN.sub(lambda m: m.group(1) + (m.group(2) or m.group(3) or "") + MASK, out)
