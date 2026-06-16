"""Small redaction helpers for logs, errors, and tool output."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

SENSITIVE_KEY_PARTS = (
    "access_token",
    "public_token",
    "link_token",
    "secret",
    "client_id",
    "authorization",
    "routing",
    "account_number",
    "account_id",
)


def redact_string(value: str, visible: int = 4) -> str:
    if not value:
        return value
    if len(value) <= visible:
        return "***"
    return f"{value[:visible]}...REDACTED"


def is_sensitive_key(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in SENSITIVE_KEY_PARTS)


def redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: "***REDACTED***" if is_sensitive_key(str(key)) else redact(nested)
            for key, nested in value.items()
        }
    if isinstance(value, str):
        return value
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray, str)):
        return [redact(item) for item in value]
    return value

