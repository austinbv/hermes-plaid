from __future__ import annotations

import json

import httpx
import pytest

from hermes_plaid.config import Settings
from hermes_plaid.plaid_client import PlaidAPIError, PlaidClient


def make_settings(tmp_path, *, products=("transactions",), transactions_days_requested=730) -> Settings:
    return Settings(
        plaid_client_id="client",
        plaid_secret="secret",
        plaid_env="sandbox",
        plaid_base_url="https://sandbox.plaid.com",
        products=products,
        transactions_days_requested=transactions_days_requested,
        country_codes=("US",),
        client_name="Hermes Finance",
        client_user_id="user",
        webhook_url=None,
        redirect_uri=None,
        home=tmp_path,
        database_path=tmp_path / "plaid.sqlite3",
        key_path=tmp_path / "secret.key",
        request_timeout_seconds=30,
        link_host="127.0.0.1",
        link_port=8765,
    )


def test_create_link_token_includes_transactions_days_requested(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.read()))
        return httpx.Response(200, json={"link_token": "link-1"})

    settings = make_settings(tmp_path)
    client = PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    client.create_link_token()

    assert requests[0]["transactions"] == {"days_requested": 730}


def test_create_link_token_omits_transactions_config_without_transactions_product(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.read()))
        return httpx.Response(200, json={"link_token": "link-1"})

    settings = make_settings(tmp_path, products=("investments",), transactions_days_requested=180)
    client = PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    client.create_link_token()

    assert "transactions" not in requests[0]


def test_plaid_client_redacts_error_body(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={
                "error_message": "invalid input",
                "error_code": "INVALID_INPUT",
                "request_id": "req-1",
                "secret": "raw-secret",
                "access_token": "access-secret",
            },
        )

    settings = make_settings(tmp_path)
    client = PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    with pytest.raises(PlaidAPIError) as exc_info:
        client.accounts_get("access-secret")

    assert exc_info.value.error_code == "INVALID_INPUT"
    assert exc_info.value.body["secret"] == "***REDACTED***"
    assert exc_info.value.body["access_token"] == "***REDACTED***"
    assert "raw-secret" not in str(exc_info.value.safe_dict())


def test_transactions_sync_uses_cursor_instead_of_days_requested(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.read()))
        return httpx.Response(
            200,
            json={"added": [], "modified": [], "removed": [], "next_cursor": "next", "has_more": False},
        )

    settings = make_settings(tmp_path)
    client = PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    client.transactions_sync("access-1", cursor="cursor-1", days_requested=180)

    assert requests[0]["cursor"] == "cursor-1"
    assert "days_requested" not in requests[0]["options"]


def test_liabilities_get_posts_access_token(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.url.path, json.loads(request.read())))
        return httpx.Response(200, json={"accounts": [], "liabilities": {}})

    settings = make_settings(tmp_path)
    client = PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    client.liabilities_get("access-1")

    assert requests == [("/liabilities/get", {"client_id": "client", "secret": "secret", "access_token": "access-1"})]


def test_investments_methods_post_filters(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((request.url.path, json.loads(request.read())))
        return httpx.Response(
            200,
            json={
                "accounts": [],
                "holdings": [],
                "securities": [],
                "investment_transactions": [],
            },
        )

    settings = make_settings(tmp_path)
    client = PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    client.investments_holdings_get("access-1", account_ids=["acct-1"])
    client.investments_transactions_get(
        "access-1",
        start_date="2026-01-01",
        end_date="2026-01-31",
        account_ids=["acct-1"],
    )

    assert requests[0] == (
        "/investments/holdings/get",
        {
            "client_id": "client",
            "secret": "secret",
            "access_token": "access-1",
            "options": {"account_ids": ["acct-1"]},
        },
    )
    assert requests[1] == (
        "/investments/transactions/get",
        {
            "client_id": "client",
            "secret": "secret",
            "access_token": "access-1",
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
            "options": {"account_ids": ["acct-1"]},
        },
    )
