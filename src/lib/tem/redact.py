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
]
# KEY=value / "key": "value" where the key name looks sensitive.
_ASSIGN = re.compile(
    r"(?i)([\"']?[\w.\-]*(?:token|secret|password|passwd|api[_-]?key|apikey|auth|credential)[\w.\-]*[\"']?\s*[:=]\s*)"
    r"([\"']?)([^\s\"',}]{4,})"
)
MASK = "«redacted»"


def redact(text: str) -> str:
    if not text:
        return text
    out = _ASSIGN.sub(lambda m: m.group(1) + m.group(2) + MASK, text)
    for pattern in _PATTERNS:
        out = pattern.sub(MASK, out)
    return out
