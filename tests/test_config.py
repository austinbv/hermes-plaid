from __future__ import annotations

import os
from pathlib import Path

import pytest

from hermes_plaid.config import ConfigError, Settings


def test_settings_require_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PLAID_CLIENT_ID", raising=False)
    monkeypatch.delenv("PLAID_SECRET", raising=False)

    with pytest.raises(ConfigError):
        Settings.from_env()


def test_settings_defaults_to_sandbox_and_transactions(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.delenv("PLAID_ENV", raising=False)
    monkeypatch.delenv("PLAID_PRODUCTS", raising=False)

    settings = Settings.from_env()

    assert settings.plaid_env == "sandbox"
    assert settings.products == ("transactions",)
    assert settings.transactions_days_requested == 730
    assert settings.plaid_base_url == "https://sandbox.plaid.com"


def test_settings_refuses_payment_products(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.setenv("PLAID_PRODUCTS", "transactions,transfer")

    with pytest.raises(ConfigError, match="do not have implemented Hermes tools"):
        Settings.from_env()


def test_settings_refuses_unimplemented_read_products(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.setenv("PLAID_PRODUCTS", "transactions,identity")

    with pytest.raises(ConfigError, match="identity"):
        Settings.from_env()


def test_settings_allows_implemented_investment_and_liability_products(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.setenv("PLAID_PRODUCTS", "transactions,investments,liabilities")

    settings = Settings.from_env()

    assert settings.products == ("transactions", "investments", "liabilities")


def test_settings_refuses_non_local_link_bind(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.setenv("HERMES_PLAID_LINK_HOST", "0.0.0.0")

    with pytest.raises(ConfigError, match="localhost"):
        Settings.from_env()


def test_settings_refuses_invalid_transactions_days_requested(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.setenv("PLAID_TRANSACTIONS_DAYS_REQUESTED", "731")

    with pytest.raises(ConfigError, match="between 1 and 730"):
        Settings.from_env()


def test_env_file_must_be_private(monkeypatch: pytest.MonkeyPatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("PLAID_CLIENT_ID=client\nPLAID_SECRET=secret\n", encoding="utf-8")
    os.chmod(env_file, 0o644)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(ConfigError, match="chmod 600"):
        Settings.from_env()


def test_blank_path_env_vars_use_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PLAID_CLIENT_ID", "client")
    monkeypatch.setenv("PLAID_SECRET", "secret")
    monkeypatch.setenv("HERMES_PLAID_HOME", "")
    monkeypatch.setenv("HERMES_PLAID_DATABASE", "")
    monkeypatch.setenv("HERMES_PLAID_KEY_FILE", "")

    settings = Settings.from_env()

    assert settings.home == Path(os.path.expanduser("~/.hermes/plaid"))
    assert settings.database_path == settings.home / "plaid.sqlite3"
    assert settings.key_path == settings.home / "secret.key"
