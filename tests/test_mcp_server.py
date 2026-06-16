from __future__ import annotations

import asyncio
import importlib
import json

from hermes_plaid import mcp_server
from hermes_plaid.config import ConfigError
from hermes_plaid.plaid_client import PlaidAPIError


def tool_names(module=mcp_server):
    return {tool.name for tool in asyncio.run(module.mcp.list_tools())}


def test_mcp_registers_only_read_tools_by_default(monkeypatch):
    monkeypatch.delenv("HERMES_PLAID_ENABLE_ADMIN_TOOLS", raising=False)
    module = importlib.reload(mcp_server)

    try:
        assert tool_names(module) == {
            "status",
            "list_items",
            "refresh_accounts",
            "list_accounts",
            "sync_transactions",
            "search_transactions",
            "spending_summary",
            "refresh_liabilities",
            "list_liabilities",
            "refresh_investment_holdings",
            "list_investment_holdings",
            "list_investment_transactions",
        }
    finally:
        importlib.reload(mcp_server)


def test_mcp_registers_admin_tools_when_explicitly_enabled(monkeypatch):
    monkeypatch.setenv("HERMES_PLAID_ENABLE_ADMIN_TOOLS", "1")
    module = importlib.reload(mcp_server)

    try:
        assert {
            "create_link_token",
            "exchange_public_token",
            "create_sandbox_item",
            "rotate_access_token",
            "remove_item",
        }.issubset(tool_names(module))
    finally:
        monkeypatch.delenv("HERMES_PLAID_ENABLE_ADMIN_TOOLS", raising=False)
        importlib.reload(mcp_server)


def test_mcp_tool_returns_json(monkeypatch):
    class FakeService:
        def status(self):
            return {"configured_items": 1}

    monkeypatch.setattr(mcp_server, "make_service", lambda: FakeService())

    assert json.loads(mcp_server.status()) == {"configured_items": 1}


def test_mcp_tool_forwards_arguments(monkeypatch):
    calls = []

    class FakeService:
        def sync_transactions(self, *, item_id=None, days_requested=None):
            calls.append({"item_id": item_id, "days_requested": days_requested})
            return {"results": []}

    monkeypatch.setattr(mcp_server, "make_service", lambda: FakeService())

    payload = json.loads(mcp_server.sync_transactions(item_id="item-1", days_requested=180))

    assert payload == {"results": []}
    assert calls == [{"item_id": "item-1", "days_requested": 180}]


def test_mcp_plaid_errors_are_redacted(monkeypatch):
    class FakeService:
        def status(self):
            raise PlaidAPIError(
                "bad credentials",
                error_code="INVALID_SECRET",
                request_id="req-1",
                status_code=400,
                body={"secret": "raw-secret"},
            )

    monkeypatch.setattr(mcp_server, "make_service", lambda: FakeService())

    payload = json.loads(mcp_server.status())

    assert payload["error"]["error"] == "bad credentials"
    assert "raw-secret" not in json.dumps(payload)


def test_mcp_config_errors_are_json(monkeypatch):
    class FakeService:
        def status(self):
            raise ConfigError("missing credentials")

    monkeypatch.setattr(mcp_server, "make_service", lambda: FakeService())

    assert json.loads(mcp_server.status()) == {"error": "missing credentials"}
