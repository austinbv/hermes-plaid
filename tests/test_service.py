from __future__ import annotations

import httpx

from hermes_plaid.config import Settings
from hermes_plaid.crypto import TokenCipher
from hermes_plaid.plaid_client import PlaidClient
from hermes_plaid.service import FinanceService
from hermes_plaid.storage import PlaidStore


def make_settings(tmp_path) -> Settings:
    return Settings(
        plaid_client_id="client",
        plaid_secret="secret",
        plaid_env="sandbox",
        plaid_base_url="https://sandbox.plaid.com",
        products=("transactions",),
        transactions_days_requested=730,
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


def test_exchange_public_token_stores_item_and_accounts(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/item/public_token/exchange":
            return httpx.Response(200, json={"access_token": "access-1", "item_id": "item-1"})
        if request.url.path == "/item/get":
            return httpx.Response(
                200,
                json={
                    "item": {
                        "item_id": "item-1",
                        "institution_id": "ins_1",
                        "institution_name": "Bank",
                        "billed_products": ["transactions"],
                        "available_products": [],
                    }
                },
            )
        if request.url.path == "/accounts/get":
            return httpx.Response(
                200,
                json={
                    "accounts": [
                        {
                            "account_id": "acct-1",
                            "name": "Checking",
                            "mask": "0000",
                            "type": "depository",
                            "subtype": "checking",
                            "balances": {"current": 100, "available": 90, "iso_currency_code": "USD"},
                        }
                    ]
                },
            )
        raise AssertionError(request.url.path)

    settings = make_settings(tmp_path)
    service = FinanceService(
        settings=settings,
        store=PlaidStore(settings.database_path, TokenCipher(settings.key_path)),
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    result = service.exchange_public_token("public-1")

    assert result["item_id"] == "item-1"
    assert service.list_accounts()["accounts"][0]["name"] == "Checking"


def test_status_omits_local_paths_and_item_ids(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1")
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    status = service.status()

    assert status == {
        "plaid_env": "sandbox",
        "products": ["transactions"],
        "country_codes": ["US"],
        "configured_items": 1,
    }


def test_transactions_sync_paginates_and_persists_cursor(tmp_path):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/transactions/sync":
            calls.append(request.read().decode("utf-8"))
            if len(calls) == 1:
                return httpx.Response(
                    200,
                    json={
                        "added": [
                            {
                                "transaction_id": "txn-1",
                                "account_id": "acct-1",
                                "date": "2026-01-01",
                                "name": "Coffee",
                                "amount": 4.25,
                            }
                        ],
                        "modified": [],
                        "removed": [],
                        "next_cursor": "cursor-1",
                        "has_more": True,
                    },
                )
            return httpx.Response(
                200,
                json={
                    "added": [],
                    "modified": [
                        {
                            "transaction_id": "txn-2",
                            "account_id": "acct-1",
                            "date": "2026-01-02",
                            "name": "Groceries",
                            "amount": 20.0,
                        }
                    ],
                    "removed": [],
                    "next_cursor": "cursor-2",
                    "has_more": False,
                },
            )
        raise AssertionError(request.url.path)

    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1")
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    result = service.sync_transactions(item_id="item-1")

    assert result["results"][0]["added"] == 1
    assert result["results"][0]["modified"] == 1
    assert store.get_item("item-1").cursor == "cursor-2"
    assert len(store.list_transactions()) == 2


def test_spending_summary_uses_positive_amounts_as_spend(tmp_path):
    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1")
    store.upsert_transactions(
        "item-1",
        [
            {
                "transaction_id": "txn-1",
                "account_id": "acct-1",
                "date": "2026-01-01",
                "name": "Coffee",
                "amount": 4.25,
                "personal_finance_category": {"primary": "FOOD_AND_DRINK"},
            },
            {
                "transaction_id": "txn-2",
                "account_id": "acct-1",
                "date": "2026-01-02",
                "name": "Payroll",
                "amount": -1000.0,
                "personal_finance_category": {"primary": "INCOME"},
            },
        ],
    )
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500)))),
    )

    summary = service.spending_summary(start_date="2026-01-01", end_date="2026-01-31")

    assert summary["total_spend"] == 4.25
    assert summary["total_income"] == 1000.0


def test_spending_summary_counts_more_than_search_limit(tmp_path):
    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1")
    store.upsert_transactions(
        "item-1",
        [
            {
                "transaction_id": f"txn-{index}",
                "account_id": "acct-1",
                "date": "2026-01-01",
                "name": "Coffee",
                "amount": 1.0,
                "personal_finance_category": {"primary": "FOOD_AND_DRINK"},
            }
            for index in range(550)
        ],
    )
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(
            settings,
            http_client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500))),
        ),
    )

    search = service.search_transactions(start_date="2026-01-01", end_date="2026-01-31", limit=500)
    summary = service.spending_summary(start_date="2026-01-01", end_date="2026-01-31")

    assert search["count"] == 500
    assert search["total_count"] == 550
    assert summary["transaction_count"] == 550
    assert summary["total_spend"] == 550.0


def test_search_transactions_rejects_invalid_date_range(tmp_path):
    settings = make_settings(tmp_path)
    service = FinanceService(
        settings=settings,
        store=PlaidStore(settings.database_path, TokenCipher(settings.key_path)),
        client=PlaidClient(
            settings,
            http_client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500))),
        ),
    )

    try:
        service.search_transactions(start_date="2026-02-01", end_date="2026-01-01")
    except ValueError as exc:
        assert "start_date" in str(exc)
    else:
        raise AssertionError("expected invalid date range to raise ValueError")


def test_remove_item_excludes_financial_data_from_service_reads(tmp_path):
    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1")
    store.upsert_accounts(
        "item-1",
        [
            {
                "account_id": "acct-1",
                "name": "Checking",
                "mask": "0000",
                "balances": {"current": 100},
            }
        ],
    )
    store.upsert_transactions(
        "item-1",
        [
            {
                "transaction_id": "txn-1",
                "account_id": "acct-1",
                "date": "2026-01-01",
                "name": "Coffee",
                "amount": 4.25,
            }
        ],
    )
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(
            settings,
            http_client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500))),
        ),
    )

    service.remove_item("item-1", remove_from_plaid=False)

    assert service.list_accounts()["accounts"] == []
    assert service.search_transactions(start_date="2026-01-01", end_date="2026-01-31")[
        "transactions"
    ] == []
    assert service.spending_summary(start_date="2026-01-01", end_date="2026-01-31")[
        "transaction_count"
    ] == 0


def test_refresh_liabilities_stores_and_sanitizes_account_numbers(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/liabilities/get":
            return httpx.Response(
                200,
                json={
                    "accounts": [
                        {
                            "account_id": "acct-loan",
                            "name": "Student Loan",
                            "mask": "1111",
                            "type": "loan",
                            "subtype": "student",
                            "balances": {"current": 12000, "iso_currency_code": "USD"},
                        }
                    ],
                    "liabilities": {
                        "student": [
                            {
                                "account_id": "acct-loan",
                                "account_number": "raw-account-number",
                                "loan_name": "Grad Loan",
                                "interest_rate_percentage": 5.5,
                                "minimum_payment_amount": 125.0,
                            }
                        ]
                    },
                },
            )
        raise AssertionError(request.url.path)

    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1", products=["liabilities"])
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    refreshed = service.refresh_liabilities()
    listed = service.list_liabilities()

    assert refreshed["items"][0]["student"][0]["loan_name"] == "Grad Loan"
    assert "account_number" not in refreshed["items"][0]["student"][0]
    assert listed["items"][0]["student"][0]["interest_rate_percentage"] == 5.5


def test_refresh_investment_holdings_stores_public_holdings(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/investments/holdings/get":
            return httpx.Response(
                200,
                json={
                    "accounts": [
                        {
                            "account_id": "acct-invest",
                            "name": "Brokerage",
                            "mask": "2222",
                            "type": "investment",
                            "subtype": "brokerage",
                            "balances": {"current": 5000, "iso_currency_code": "USD"},
                        }
                    ],
                    "holdings": [
                        {
                            "account_id": "acct-invest",
                            "security_id": "sec-1",
                            "quantity": 10,
                            "institution_value": 1234.5,
                        }
                    ],
                    "securities": [
                        {
                            "security_id": "sec-1",
                            "ticker_symbol": "VTI",
                            "name": "Vanguard Total Stock Market ETF",
                            "type": "etf",
                        }
                    ],
                },
            )
        raise AssertionError(request.url.path)

    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1", products=["investments"])
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    refreshed = service.refresh_investment_holdings()
    listed = service.list_investment_holdings()

    assert refreshed["items"][0]["holdings"][0]["quantity"] == 10
    assert listed["items"][0]["securities"][0]["ticker_symbol"] == "VTI"


def test_list_investment_transactions_fetches_and_limits(tmp_path):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.read().decode("utf-8"))
        if request.url.path == "/investments/transactions/get":
            return httpx.Response(
                200,
                json={
                    "accounts": [],
                    "securities": [{"security_id": "sec-1", "ticker_symbol": "VTI"}],
                    "investment_transactions": [
                        {
                            "investment_transaction_id": "itxn-1",
                            "account_id": "acct-invest",
                            "security_id": "sec-1",
                            "date": "2026-01-05",
                            "name": "Buy VTI",
                            "amount": -100.0,
                            "quantity": 1,
                            "type": "buy",
                        },
                        {
                            "investment_transaction_id": "itxn-2",
                            "account_id": "acct-invest",
                            "security_id": "sec-1",
                            "date": "2026-01-06",
                            "name": "Dividend",
                            "amount": 2.5,
                            "quantity": 0,
                            "type": "cash",
                        },
                    ],
                },
            )
        raise AssertionError(request.url.path)

    settings = make_settings(tmp_path)
    store = PlaidStore(settings.database_path, TokenCipher(settings.key_path))
    store.save_item(item_id="item-1", access_token="access-1", products=["investments"])
    service = FinanceService(
        settings=settings,
        store=store,
        client=PlaidClient(settings, http_client=httpx.Client(transport=httpx.MockTransport(handler))),
    )

    result = service.list_investment_transactions(
        start_date="2026-01-01",
        end_date="2026-01-31",
        limit=1,
    )

    assert result["count"] == 1
    assert result["total_count"] == 2
    assert result["investment_transactions"][0]["investment_transaction_id"] == "itxn-2"
    assert result["securities"][0]["ticker_symbol"] == "VTI"
    assert '"start_date":"2026-01-01"' in requests[0]
