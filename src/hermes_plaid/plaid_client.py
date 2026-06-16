"""Thin Plaid API client.

The official Plaid SDK is useful for large web apps. For this local MCP server,
direct HTTPS calls keep the runtime small and make request/response redaction easy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from .config import Settings
from .redaction import redact


@dataclass
class PlaidAPIError(RuntimeError):
    message: str
    error_code: str | None = None
    request_id: str | None = None
    status_code: int | None = None
    body: dict[str, Any] | None = None

    def __str__(self) -> str:
        parts = [self.message]
        if self.error_code:
            parts.append(f"code={self.error_code}")
        if self.request_id:
            parts.append(f"request_id={self.request_id}")
        if self.status_code:
            parts.append(f"status={self.status_code}")
        return " ".join(parts)

    def safe_dict(self) -> dict[str, Any]:
        return redact(
            {
                "error": self.message,
                "error_code": self.error_code,
                "request_id": self.request_id,
                "status_code": self.status_code,
            }
        )


class PlaidClient:
    def __init__(self, settings: Settings, *, http_client: httpx.Client | None = None):
        self.settings = settings
        self.http_client = http_client or httpx.Client(timeout=settings.request_timeout_seconds)

    def close(self) -> None:
        self.http_client.close()

    def _post(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = {
            "client_id": self.settings.plaid_client_id,
            "secret": self.settings.plaid_secret,
            **payload,
        }
        url = f"{self.settings.plaid_base_url}{endpoint}"
        try:
            response = self.http_client.post(url, json=body)
        except httpx.HTTPError as exc:
            raise PlaidAPIError(f"Plaid request failed: {exc.__class__.__name__}") from exc

        try:
            data = response.json()
        except ValueError:
            data = {"raw": response.text[:500]}

        if response.status_code >= 400:
            raise PlaidAPIError(
                data.get("error_message") or data.get("display_message") or "Plaid API error",
                error_code=data.get("error_code"),
                request_id=data.get("request_id"),
                status_code=response.status_code,
                body=redact(data),
            )
        return data

    def create_link_token(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "client_name": self.settings.client_name[:30],
            "country_codes": list(self.settings.country_codes),
            "language": "en",
            "products": list(self.settings.products),
            "user": {"client_user_id": self.settings.client_user_id},
        }
        if self.settings.webhook_url:
            payload["webhook"] = self.settings.webhook_url
        if self.settings.redirect_uri:
            payload["redirect_uri"] = self.settings.redirect_uri
        if "transactions" in self.settings.products and self.settings.transactions_days_requested:
            payload["transactions"] = {
                "days_requested": self.settings.transactions_days_requested,
            }
        return self._post("/link/token/create", payload)

    def exchange_public_token(self, public_token: str) -> dict[str, Any]:
        return self._post("/item/public_token/exchange", {"public_token": public_token})

    def item_get(self, access_token: str) -> dict[str, Any]:
        return self._post("/item/get", {"access_token": access_token})

    def item_remove(self, access_token: str) -> dict[str, Any]:
        return self._post("/item/remove", {"access_token": access_token})

    def item_access_token_invalidate(self, access_token: str) -> dict[str, Any]:
        return self._post("/item/access_token/invalidate", {"access_token": access_token})

    def accounts_get(self, access_token: str) -> dict[str, Any]:
        return self._post("/accounts/get", {"access_token": access_token})

    def accounts_balance_get(self, access_token: str) -> dict[str, Any]:
        return self._post("/accounts/balance/get", {"access_token": access_token})

    def transactions_sync(
        self,
        access_token: str,
        *,
        cursor: str | None,
        count: int = 500,
        days_requested: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "access_token": access_token,
            "count": count,
            "options": {
                "include_original_description": False,
                "personal_finance_category_version": "v2",
            },
        }
        if cursor:
            payload["cursor"] = cursor
        elif days_requested:
            payload["options"]["days_requested"] = days_requested
        return self._post("/transactions/sync", payload)

    def liabilities_get(self, access_token: str) -> dict[str, Any]:
        return self._post("/liabilities/get", {"access_token": access_token})

    def investments_holdings_get(
        self,
        access_token: str,
        *,
        account_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"access_token": access_token}
        if account_ids:
            payload["options"] = {"account_ids": account_ids}
        return self._post("/investments/holdings/get", payload)

    def investments_transactions_get(
        self,
        access_token: str,
        *,
        start_date: str,
        end_date: str,
        account_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "access_token": access_token,
            "start_date": start_date,
            "end_date": end_date,
        }
        if account_ids:
            payload["options"] = {"account_ids": account_ids}
        return self._post("/investments/transactions/get", payload)

    def sandbox_public_token_create(
        self,
        *,
        institution_id: str,
        initial_products: list[str],
    ) -> dict[str, Any]:
        if self.settings.plaid_env != "sandbox":
            raise PlaidAPIError("Sandbox public token creation is only available in PLAID_ENV=sandbox")
        return self._post(
            "/sandbox/public_token/create",
            {
                "institution_id": institution_id,
                "initial_products": initial_products,
            },
        )
