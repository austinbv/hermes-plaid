"""Domain service used by the MCP tools, CLI, and local Link server."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from .config import Settings
from .crypto import TokenCipher
from .plaid_client import PlaidAPIError, PlaidClient
from .storage import PlaidStore


def default_start_date() -> str:
    return (date.today() - timedelta(days=30)).isoformat()


def default_investment_start_date() -> str:
    return (date.today() - timedelta(days=365)).isoformat()


def today() -> str:
    return date.today().isoformat()


def make_service(settings: Settings | None = None) -> "FinanceService":
    resolved = settings or Settings.from_env()
    cipher = TokenCipher(resolved.key_path)
    store = PlaidStore(resolved.database_path, cipher)
    client = PlaidClient(resolved)
    return FinanceService(settings=resolved, store=store, client=client)


@dataclass
class SyncResult:
    item_id: str
    added: int
    modified: int
    removed: int
    cursor: str | None


class FinanceService:
    def __init__(self, *, settings: Settings, store: PlaidStore, client: PlaidClient):
        self.settings = settings
        self.store = store
        self.client = client

    def status(self) -> dict[str, Any]:
        items = self.store.list_items()
        return {
            "plaid_env": self.settings.plaid_env,
            "products": list(self.settings.products),
            "country_codes": list(self.settings.country_codes),
            "configured_items": len(items),
        }

    def create_link_token(self) -> dict[str, Any]:
        response = self.client.create_link_token()
        return {
            "link_token": response["link_token"],
            "expiration": response.get("expiration"),
            "request_id": response.get("request_id"),
        }

    def exchange_public_token(self, public_token: str) -> dict[str, Any]:
        exchange = self.client.exchange_public_token(public_token)
        access_token = exchange["access_token"]
        item_id = exchange["item_id"]
        item_info = self.client.item_get(access_token).get("item", {})
        self.store.save_item(
            item_id=item_id,
            access_token=access_token,
            institution_id=item_info.get("institution_id"),
            institution_name=item_info.get("institution_name"),
            products=item_info.get("billed_products") or [],
            available_products=item_info.get("available_products") or [],
        )
        account_result = self.refresh_accounts(item_id=item_id)
        return {
            "item_id": item_id,
            "request_id": exchange.get("request_id"),
            "accounts_stored": len(account_result["accounts"]),
        }

    def create_sandbox_item(self, institution_id: str = "ins_109508") -> dict[str, Any]:
        public_token = self.client.sandbox_public_token_create(
            institution_id=institution_id,
            initial_products=list(self.settings.products),
        )["public_token"]
        return self.exchange_public_token(public_token)

    def list_items(self) -> dict[str, Any]:
        return {
            "items": [
                {
                    "item_id": item.item_id,
                    "institution_id": item.institution_id,
                    "institution_name": item.institution_name,
                    "products": item.products,
                    "available_products": item.available_products,
                    "has_transactions_cursor": item.cursor is not None,
                    "created_at": item.created_at,
                    "updated_at": item.updated_at,
                }
                for item in self.store.list_items()
            ]
        }

    def refresh_accounts(self, *, item_id: str | None = None, realtime_balances: bool = False) -> dict[str, Any]:
        items = [self.store.get_item(item_id)] if item_id else self.store.list_items()
        stored = []
        for item in items:
            response = (
                self.client.accounts_balance_get(item.access_token)
                if realtime_balances
                else self.client.accounts_get(item.access_token)
            )
            accounts = response.get("accounts", [])
            self.store.upsert_accounts(item.item_id, accounts)
            stored.extend(self._public_account(account, item.item_id) for account in accounts)
        return {"accounts": stored}

    def list_accounts(self) -> dict[str, Any]:
        return {
            "accounts": [
                self._public_account(account, account.get("_item_id"))
                for account in self.store.list_accounts()
            ]
        }

    def refresh_liabilities(self, *, item_id: str | None = None) -> dict[str, Any]:
        snapshots = []
        for item in self._items_for_product("liabilities", item_id=item_id):
            response = self.client.liabilities_get(item.access_token)
            accounts = response.get("accounts", [])
            if accounts:
                self.store.upsert_accounts(item.item_id, accounts)
            self.store.upsert_product_snapshot(item.item_id, "liabilities", response)
            response["_item_id"] = item.item_id
            snapshots.append(self._public_liabilities(response))
        return {"items": snapshots}

    def list_liabilities(self, *, item_id: str | None = None) -> dict[str, Any]:
        return {
            "items": [
                self._public_liabilities(snapshot)
                for snapshot in self.store.list_product_snapshots("liabilities", item_id=item_id)
            ]
        }

    def refresh_investment_holdings(
        self,
        *,
        item_id: str | None = None,
        account_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        snapshots = []
        for item in self._items_for_product("investments", item_id=item_id):
            response = self.client.investments_holdings_get(
                item.access_token,
                account_ids=account_ids,
            )
            accounts = response.get("accounts", [])
            if accounts:
                self.store.upsert_accounts(item.item_id, accounts)
            self.store.upsert_product_snapshot(item.item_id, "investment_holdings", response)
            response["_item_id"] = item.item_id
            snapshots.append(self._public_investment_holdings(response))
        return {"items": snapshots}

    def list_investment_holdings(self, *, item_id: str | None = None) -> dict[str, Any]:
        return {
            "items": [
                self._public_investment_holdings(snapshot)
                for snapshot in self.store.list_product_snapshots("investment_holdings", item_id=item_id)
            ]
        }

    def list_investment_transactions(
        self,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        item_id: str | None = None,
        account_ids: list[str] | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        start, end = self._date_range(start_date or default_investment_start_date(), end_date)
        bounded_limit = min(max(limit, 1), 500)

        transactions: list[dict[str, Any]] = []
        securities_by_id: dict[str, dict[str, Any]] = {}
        accounts: list[dict[str, Any]] = []

        for item in self._items_for_product("investments", item_id=item_id):
            response = self.client.investments_transactions_get(
                item.access_token,
                start_date=start,
                end_date=end,
                account_ids=account_ids,
            )
            if response.get("accounts"):
                self.store.upsert_accounts(item.item_id, response["accounts"])
            accounts.extend(self._public_account(account, item.item_id) for account in response.get("accounts", []))
            for security in response.get("securities", []):
                security_id = security.get("security_id")
                if security_id:
                    securities_by_id[security_id] = self._public_security(security)
            transactions.extend(
                self._public_investment_transaction(transaction, item.item_id)
                for transaction in response.get("investment_transactions", [])
            )

        transactions.sort(key=lambda txn: (txn.get("date") or "", txn.get("name") or ""), reverse=True)
        limited = transactions[:bounded_limit]
        return {
            "start_date": start,
            "end_date": end,
            "investment_transactions": limited,
            "count": len(limited),
            "total_count": len(transactions),
            "limit": bounded_limit,
            "accounts": accounts,
            "securities": list(securities_by_id.values()),
        }

    def sync_transactions(
        self,
        *,
        item_id: str | None = None,
        days_requested: int | None = None,
    ) -> dict[str, Any]:
        items = [self.store.get_item(item_id)] if item_id else self.store.list_items()
        results = []
        for item in items:
            results.append(self._sync_one_item(item.item_id, item.access_token, item.cursor, days_requested))
        return {
            "results": [
                {
                    "item_id": result.item_id,
                    "added": result.added,
                    "modified": result.modified,
                    "removed": result.removed,
                    "has_cursor": result.cursor is not None,
                }
                for result in results
            ]
        }

    def _sync_one_item(
        self,
        item_id: str,
        access_token: str,
        cursor: str | None,
        days_requested: int | None,
    ) -> SyncResult:
        run_id = self.store.start_sync_run(item_id)
        added_total = 0
        modified_total = 0
        removed_total = 0
        latest_cursor = cursor
        restart_attempted = False

        try:
            while True:
                try:
                    response = self.client.transactions_sync(
                        access_token,
                        cursor=latest_cursor,
                        days_requested=days_requested,
                    )
                except PlaidAPIError as exc:
                    if (
                        exc.error_code == "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"
                        and not restart_attempted
                    ):
                        latest_cursor = cursor
                        restart_attempted = True
                        added_total = modified_total = removed_total = 0
                        continue
                    raise

                added = response.get("added", [])
                modified = response.get("modified", [])
                removed = response.get("removed", [])
                self.store.upsert_transactions(item_id, added)
                self.store.upsert_transactions(item_id, modified)
                self.store.mark_transactions_removed(item_id, removed)

                added_total += len(added)
                modified_total += len(modified)
                removed_total += len(removed)
                latest_cursor = response.get("next_cursor", latest_cursor)

                if not response.get("has_more"):
                    self.store.update_item_cursor(item_id, latest_cursor)
                    self.store.finish_sync_run(
                        run_id,
                        status="success",
                        added_count=added_total,
                        modified_count=modified_total,
                        removed_count=removed_total,
                    )
                    return SyncResult(item_id, added_total, modified_total, removed_total, latest_cursor)
        except Exception as exc:
            self.store.finish_sync_run(run_id, status="error", error=str(exc))
            raise

    def _items_for_product(self, product: str, *, item_id: str | None = None):
        items = [self.store.get_item(item_id)] if item_id else self.store.list_items()
        matching = [item for item in items if product in item.products]
        if item_id and not matching:
            raise ValueError(f"Plaid product {product!r} is not enabled for item_id {item_id}")
        return matching

    def search_transactions(
        self,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        query: str | None = None,
        account_id: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        bounded_limit = min(max(limit, 1), 500)
        matches = self._matching_transactions(
            start_date=start_date,
            end_date=end_date,
            query=query,
            account_id=account_id,
            min_amount=min_amount,
            max_amount=max_amount,
        )

        limited = matches[:bounded_limit]
        return {
            "transactions": limited,
            "count": len(limited),
            "total_count": len(matches),
            "limit": bounded_limit,
        }

    def spending_summary(
        self,
        *,
        start_date: str | None = None,
        end_date: str | None = None,
        group_by: str = "category",
    ) -> dict[str, Any]:
        if group_by not in {"category", "merchant", "account"}:
            raise ValueError("group_by must be one of: category, merchant, account")

        transactions = self._matching_transactions(
            start_date=start_date,
            end_date=end_date,
        )
        totals: dict[str, float] = {}
        spend = 0.0
        income = 0.0

        for txn in transactions:
            amount = float(txn.get("amount") or 0)
            if amount > 0:
                spend += amount
            elif amount < 0:
                income += abs(amount)

            key = self._summary_key(txn, group_by)
            totals[key] = totals.get(key, 0.0) + amount

        grouped = [
            {"name": key, "amount": round(value, 2)}
            for key, value in sorted(totals.items(), key=lambda item: abs(item[1]), reverse=True)
        ]
        return {
            "start_date": start_date or default_start_date(),
            "end_date": end_date or today(),
            "transaction_count": len(transactions),
            "total_spend": round(spend, 2),
            "total_income": round(income, 2),
            "group_by": group_by,
            "groups": grouped,
        }

    def _matching_transactions(
        self,
        *,
        start_date: str | None,
        end_date: str | None,
        query: str | None = None,
        account_id: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
    ) -> list[dict[str, Any]]:
        start, end = self._date_range(start_date, end_date)
        normalized_query = query.lower() if query else None

        matches = []
        for txn in self.store.list_transactions():
            txn_date = txn.get("date")
            if txn_date:
                self._parse_iso_date(txn_date, "transaction date")
                if txn_date < start or txn_date > end:
                    continue
            if account_id and txn.get("account_id") != account_id:
                continue
            amount = float(txn.get("amount") or 0)
            if min_amount is not None and amount < min_amount:
                continue
            if max_amount is not None and amount > max_amount:
                continue
            if normalized_query:
                haystack = " ".join(
                    str(txn.get(key) or "")
                    for key in ("name", "merchant_name", "original_description")
                ).lower()
                if normalized_query not in haystack:
                    continue
            matches.append(self._public_transaction(txn))

        matches.sort(key=lambda txn: (txn.get("date") or "", txn.get("name") or ""), reverse=True)
        return matches

    def _date_range(self, start_date: str | None, end_date: str | None) -> tuple[str, str]:
        start = start_date or default_start_date()
        end = end_date or today()
        parsed_start = self._parse_iso_date(start, "start_date")
        parsed_end = self._parse_iso_date(end, "end_date")
        if parsed_start > parsed_end:
            raise ValueError("start_date must be on or before end_date")
        return start, end

    def _parse_iso_date(self, value: str, field: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field} must be an ISO date in YYYY-MM-DD format") from exc

    def rotate_access_token(self, item_id: str) -> dict[str, Any]:
        item = self.store.get_item(item_id)
        response = self.client.item_access_token_invalidate(item.access_token)
        self.store.rotate_item_access_token(item_id, response["new_access_token"])
        return {"item_id": item_id, "rotated": True, "request_id": response.get("request_id")}

    def remove_item(self, item_id: str, *, remove_from_plaid: bool = True) -> dict[str, Any]:
        item = self.store.get_item(item_id)
        request_id = None
        if remove_from_plaid:
            request_id = self.client.item_remove(item.access_token).get("request_id")
        self.store.mark_item_removed(item_id)
        return {"item_id": item_id, "removed": True, "removed_from_plaid": remove_from_plaid, "request_id": request_id}

    def _public_account(self, account: dict[str, Any], item_id: str | None) -> dict[str, Any]:
        balances = account.get("balances") or {}
        return {
            "item_id": item_id,
            "account_id": account.get("account_id"),
            "name": account.get("name"),
            "official_name": account.get("official_name"),
            "mask": account.get("mask"),
            "type": account.get("type"),
            "subtype": account.get("subtype"),
            "balances": {
                "available": balances.get("available"),
                "current": balances.get("current"),
                "limit": balances.get("limit"),
                "iso_currency_code": balances.get("iso_currency_code"),
            },
        }

    def _public_transaction(self, txn: dict[str, Any]) -> dict[str, Any]:
        pfc = txn.get("personal_finance_category") or {}
        return {
            "item_id": txn.get("_item_id"),
            "transaction_id": txn.get("transaction_id"),
            "account_id": txn.get("account_id"),
            "date": txn.get("date"),
            "authorized_date": txn.get("authorized_date"),
            "name": txn.get("name"),
            "merchant_name": txn.get("merchant_name"),
            "amount": txn.get("amount"),
            "iso_currency_code": txn.get("iso_currency_code"),
            "pending": txn.get("pending"),
            "category": txn.get("category"),
            "personal_finance_category": {
                "primary": pfc.get("primary"),
                "detailed": pfc.get("detailed"),
                "confidence_level": pfc.get("confidence_level"),
            },
            "payment_channel": txn.get("payment_channel"),
        }

    def _public_liabilities(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        liabilities = snapshot.get("liabilities") or {}
        return {
            "item_id": snapshot.get("_item_id"),
            "accounts": [
                self._public_account(account, snapshot.get("_item_id"))
                for account in snapshot.get("accounts", [])
            ],
            "credit": [
                self._pick(
                    liability,
                    (
                        "account_id",
                        "aprs",
                        "is_overdue",
                        "last_payment_amount",
                        "last_payment_date",
                        "last_statement_balance",
                        "last_statement_issue_date",
                        "minimum_payment_amount",
                        "next_payment_due_date",
                    ),
                )
                for liability in liabilities.get("credit", [])
            ],
            "mortgage": [
                self._pick(
                    liability,
                    (
                        "account_id",
                        "current_late_fee",
                        "escrow_balance",
                        "has_pmi",
                        "has_prepayment_penalty",
                        "interest_rate",
                        "last_payment_amount",
                        "last_payment_date",
                        "loan_term",
                        "loan_type_description",
                        "maturity_date",
                        "next_monthly_payment",
                        "next_payment_due_date",
                        "origination_date",
                        "origination_principal_amount",
                        "past_due_amount",
                        "ytd_interest_paid",
                        "ytd_principal_paid",
                    ),
                )
                for liability in liabilities.get("mortgage", [])
            ],
            "student": [
                self._pick(
                    liability,
                    (
                        "account_id",
                        "disbursement_dates",
                        "expected_payoff_date",
                        "guarantor",
                        "interest_rate_percentage",
                        "is_overdue",
                        "last_payment_amount",
                        "last_payment_date",
                        "last_statement_issue_date",
                        "loan_name",
                        "loan_status",
                        "minimum_payment_amount",
                        "next_payment_due_date",
                        "origination_date",
                        "origination_principal_amount",
                        "outstanding_interest_amount",
                        "repayment_plan",
                        "sequence_number",
                        "ytd_interest_paid",
                        "ytd_principal_paid",
                    ),
                )
                for liability in liabilities.get("student", [])
            ],
        }

    def _public_investment_holdings(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        return {
            "item_id": snapshot.get("_item_id"),
            "accounts": [
                self._public_account(account, snapshot.get("_item_id"))
                for account in snapshot.get("accounts", [])
            ],
            "holdings": [
                self._pick(
                    holding,
                    (
                        "account_id",
                        "security_id",
                        "institution_price",
                        "institution_price_as_of",
                        "institution_value",
                        "cost_basis",
                        "quantity",
                        "iso_currency_code",
                        "unofficial_currency_code",
                    ),
                )
                for holding in snapshot.get("holdings", [])
            ],
            "securities": [
                self._public_security(security) for security in snapshot.get("securities", [])
            ],
        }

    def _public_security(self, security: dict[str, Any]) -> dict[str, Any]:
        return self._pick(
            security,
            (
                "security_id",
                "ticker_symbol",
                "name",
                "type",
                "close_price",
                "close_price_as_of",
                "iso_currency_code",
                "unofficial_currency_code",
                "market_identifier_code",
                "sector",
                "industry",
            ),
        )

    def _public_investment_transaction(
        self, transaction: dict[str, Any], item_id: str | None
    ) -> dict[str, Any]:
        public = self._pick(
            transaction,
            (
                "investment_transaction_id",
                "account_id",
                "security_id",
                "date",
                "name",
                "quantity",
                "amount",
                "price",
                "fees",
                "type",
                "subtype",
                "iso_currency_code",
                "unofficial_currency_code",
            ),
        )
        public["item_id"] = item_id
        return public

    def _pick(self, value: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
        return {key: value.get(key) for key in keys if key in value}

    def _summary_key(self, txn: dict[str, Any], group_by: str) -> str:
        if group_by == "merchant":
            return txn.get("merchant_name") or txn.get("name") or "Unknown merchant"
        if group_by == "account":
            return txn.get("account_id") or "Unknown account"
        pfc = txn.get("personal_finance_category") or {}
        return pfc.get("primary") or (txn.get("category") or ["Uncategorized"])[0]
