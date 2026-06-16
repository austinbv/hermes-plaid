from __future__ import annotations

import os
import sqlite3

import pytest

from hermes_plaid.crypto import CryptoError, TokenCipher
from hermes_plaid.storage import PlaidStore


def test_store_encrypts_item_token_and_transaction_data(tmp_path):
    store = PlaidStore(tmp_path / "plaid.sqlite3", TokenCipher(tmp_path / "secret.key"))

    store.save_item(item_id="item-1", access_token="fake-token-value")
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

    item = store.get_item("item-1")
    transactions = store.list_transactions()

    assert item.access_token == "fake-token-value"
    assert transactions[0]["name"] == "Coffee"

    conn = sqlite3.connect(tmp_path / "plaid.sqlite3")
    raw_item = conn.execute("SELECT access_token_ciphertext FROM items").fetchone()[0]
    raw_account_count = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    raw_txn = conn.execute("SELECT data_ciphertext FROM transactions").fetchone()[0]
    conn.close()

    assert "fake-token-value" not in raw_item
    assert raw_account_count == 0
    assert "Coffee" not in raw_txn


def test_store_encrypts_account_data(tmp_path):
    store = PlaidStore(tmp_path / "plaid.sqlite3", TokenCipher(tmp_path / "secret.key"))
    store.save_item(item_id="item-1", access_token="fake-token-value")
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

    conn = sqlite3.connect(tmp_path / "plaid.sqlite3")
    raw_account = conn.execute("SELECT data_ciphertext FROM accounts").fetchone()[0]
    conn.close()

    assert "Checking" not in raw_account
    assert "0000" not in raw_account


def test_key_and_database_files_are_private(tmp_path):
    key_path = tmp_path / "secret.key"
    db_path = tmp_path / "plaid.sqlite3"
    PlaidStore(db_path, TokenCipher(key_path))

    assert os.stat(key_path).st_mode & 0o077 == 0
    assert os.stat(db_path).st_mode & 0o077 == 0


def test_state_directory_is_private_under_permissive_umask(tmp_path):
    state_dir = tmp_path / "state"
    original_umask = os.umask(0)
    try:
        PlaidStore(state_dir / "plaid.sqlite3", TokenCipher(state_dir / "secret.key"))
    finally:
        os.umask(original_umask)

    assert os.stat(state_dir).st_mode & 0o077 == 0


def test_wrong_key_cannot_decrypt_token(tmp_path):
    store = PlaidStore(tmp_path / "plaid.sqlite3", TokenCipher(tmp_path / "secret.key"))
    store.save_item(item_id="item-1", access_token="fake-token-value")

    wrong_key_store = PlaidStore(tmp_path / "plaid.sqlite3", TokenCipher(tmp_path / "wrong.key"))

    with pytest.raises(CryptoError):
        wrong_key_store.get_item("item-1")


def test_removed_item_data_is_excluded_from_default_reads(tmp_path):
    store = PlaidStore(tmp_path / "plaid.sqlite3", TokenCipher(tmp_path / "secret.key"))
    store.save_item(item_id="item-1", access_token="fake-token-value")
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

    store.mark_item_removed("item-1")

    assert store.list_accounts() == []
    assert store.list_accounts(item_id="item-1") == []
    assert store.list_transactions() == []
    assert store.list_transactions(item_id="item-1") == []


def test_product_snapshots_are_encrypted_and_exclude_removed_items(tmp_path):
    store = PlaidStore(tmp_path / "plaid.sqlite3", TokenCipher(tmp_path / "secret.key"))
    store.save_item(item_id="item-1", access_token="fake-token-value")
    store.upsert_product_snapshot(
        "item-1",
        "liabilities",
        {"liabilities": {"student": [{"account_number": "123456", "loan_name": "Grad Loan"}]}},
    )

    assert store.list_product_snapshots("liabilities")[0]["liabilities"]["student"][0][
        "loan_name"
    ] == "Grad Loan"

    conn = sqlite3.connect(tmp_path / "plaid.sqlite3")
    raw_snapshot = conn.execute("SELECT data_ciphertext FROM product_snapshots").fetchone()[0]
    conn.close()

    assert "Grad Loan" not in raw_snapshot
    assert "123456" not in raw_snapshot

    store.mark_item_removed("item-1")

    assert store.list_product_snapshots("liabilities") == []
