"""Redaction of secrets from error strings, logs and records (R21).

The value of any configured API key must never appear in an attempt record,
transcript, spend log or console output. ``redact`` removes the current
process's provider key values, ``Bearer`` credentials and typical key-looking
tokens. It is deliberately cheap so it can be applied at every error boundary.
"""

from __future__ import annotations

import os
import re

_KEY_ENV_VARS = (
    "DEEPSEEK_API_KEY",
    "GG_API_KEY",
    "HMS_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "OPENAI_API_KEY",
)

_PATTERNS = (
    re.compile(r"(?i)(bearer\s+)\S+"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{6,}\b"),
)


def secret_values() -> list[str]:
    """Return non-empty key values from the current environment (never logged)."""
    return [v for name in _KEY_ENV_VARS if (v := os.environ.get(name))]


def redact(text: object) -> str:
    """Return ``str(text)`` with any known secret or key-like token removed."""
    out = str(text)
    for value in secret_values():
        if value:
            out = out.replace(value, "[REDACTED]")
    for pattern in _PATTERNS:
        out = pattern.sub(lambda m: (m.group(1) if m.lastindex else "") + "[REDACTED]", out)
    return out
