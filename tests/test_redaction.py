from __future__ import annotations

from hermes_plaid.redaction import redact, redact_string


def test_redact_sensitive_keys():
    payload = {
        "access_token": "token-value",
        "nested": {"public_token": "public-value", "name": "Coffee"},
        "transactions": [{"account_id": "abc", "amount": 12.3}],
    }

    redacted = redact(payload)

    assert redacted["access_token"] == "***REDACTED***"
    assert redacted["nested"]["public_token"] == "***REDACTED***"
    assert redacted["nested"]["name"] == "Coffee"
    assert redacted["transactions"][0]["account_id"] == "***REDACTED***"


def test_redact_string_keeps_short_prefix():
    assert redact_string("sandbox-token-example").startswith("sand")
    assert redact_string("abc") == "***"
