"""MCP tool server for Hermes Agent."""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from typing import Any

from mcp.server.fastmcp import FastMCP

from .config import ConfigError, load_env_file
from .plaid_client import PlaidAPIError
from .service import make_service

load_env_file()

mcp = FastMCP("hermes-plaid")


def _admin_tools_enabled() -> bool:
    return os.getenv("HERMES_PLAID_ENABLE_ADMIN_TOOLS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _tool(*, admin: bool = False) -> Callable:
    def decorator(fn: Callable) -> Callable:
        if admin and not _admin_tools_enabled():
            return fn
        return mcp.tool()(fn)

    return decorator


def _json_result(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True)


def _safe_call(fn, *args, **kwargs) -> str:
    try:
        return _json_result(fn(*args, **kwargs))
    except PlaidAPIError as exc:
        return _json_result({"error": exc.safe_dict()})
    except (ConfigError, KeyError, ValueError) as exc:
        return _json_result({"error": str(exc)})


@_tool()
def status() -> str:
    """Return redacted Plaid integration configuration and local item count."""

    return _safe_call(make_service().status)


@_tool(admin=True)
def create_link_token() -> str:
    """Create a Plaid Link token for the local account-connection page."""

    return _safe_call(make_service().create_link_token)


@_tool(admin=True)
def exchange_public_token(public_token: str) -> str:
    """Exchange a Plaid public token from Link and store the Item token encrypted locally."""

    return _safe_call(make_service().exchange_public_token, public_token)


@_tool(admin=True)
def create_sandbox_item(institution_id: str = "ins_109508") -> str:
    """Create and store a Sandbox Item without using Link. Only works in PLAID_ENV=sandbox."""

    return _safe_call(make_service().create_sandbox_item, institution_id)


@_tool()
def list_items() -> str:
    """List configured Plaid Items without exposing access tokens."""

    return _safe_call(make_service().list_items)


@_tool()
def refresh_accounts(item_id: str | None = None, realtime_balances: bool = False) -> str:
    """Refresh Plaid accounts, optionally using realtime balances."""

    return _safe_call(make_service().refresh_accounts, item_id=item_id, realtime_balances=realtime_balances)


@_tool()
def list_accounts() -> str:
    """List locally stored bank accounts and balances."""

    return _safe_call(make_service().list_accounts)


@_tool()
def sync_transactions(item_id: str | None = None, days_requested: int | None = None) -> str:
    """Sync Plaid transactions incrementally using Plaid's cursor-based sync endpoint."""

    return _safe_call(make_service().sync_transactions, item_id=item_id, days_requested=days_requested)


@_tool()
def search_transactions(
    start_date: str | None = None,
    end_date: str | None = None,
    query: str | None = None,
    account_id: str | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    limit: int = 100,
) -> str:
    """Search locally stored transactions by date, merchant/name, account, and amount bounds."""

    return _safe_call(
        make_service().search_transactions,
        start_date=start_date,
        end_date=end_date,
        query=query,
        account_id=account_id,
        min_amount=min_amount,
        max_amount=max_amount,
        limit=limit,
    )


@_tool()
def spending_summary(
    start_date: str | None = None,
    end_date: str | None = None,
    group_by: str = "category",
) -> str:
    """Summarize spending and income by category, merchant, or account."""

    return _safe_call(
        make_service().spending_summary,
        start_date=start_date,
        end_date=end_date,
        group_by=group_by,
    )


@_tool()
def refresh_liabilities(item_id: str | None = None) -> str:
    """Refresh cached loan and credit liability details for enabled Items."""

    return _safe_call(make_service().refresh_liabilities, item_id=item_id)


@_tool()
def list_liabilities(item_id: str | None = None) -> str:
    """List cached loan and credit liability details without raw account numbers."""

    return _safe_call(make_service().list_liabilities, item_id=item_id)


@_tool()
def refresh_investment_holdings(
    item_id: str | None = None,
    account_ids: list[str] | None = None,
) -> str:
    """Refresh cached investment accounts, holdings, and securities."""

    return _safe_call(
        make_service().refresh_investment_holdings,
        item_id=item_id,
        account_ids=account_ids,
    )


@_tool()
def list_investment_holdings(item_id: str | None = None) -> str:
    """List cached investment accounts, holdings, and securities."""

    return _safe_call(make_service().list_investment_holdings, item_id=item_id)


@_tool()
def list_investment_transactions(
    start_date: str | None = None,
    end_date: str | None = None,
    item_id: str | None = None,
    account_ids: list[str] | None = None,
    limit: int = 100,
) -> str:
    """List Plaid investment transactions by date range for enabled investment Items."""

    return _safe_call(
        make_service().list_investment_transactions,
        start_date=start_date,
        end_date=end_date,
        item_id=item_id,
        account_ids=account_ids,
        limit=limit,
    )


@_tool(admin=True)
def rotate_access_token(item_id: str) -> str:
    """Rotate a stored Plaid access token for one Item."""

    return _safe_call(make_service().rotate_access_token, item_id)


@_tool(admin=True)
def remove_item(item_id: str, remove_from_plaid: bool = True) -> str:
    """Remove a Plaid Item locally and optionally call Plaid /item/remove."""

    return _safe_call(make_service().remove_item, item_id, remove_from_plaid=remove_from_plaid)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
