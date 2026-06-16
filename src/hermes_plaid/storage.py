"""Encrypted SQLite storage for Plaid Items, accounts, and transactions."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator

from .crypto import TokenCipher


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _chmod_private(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except PermissionError:
        pass


def _ensure_private_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except PermissionError:
        pass


@dataclass(frozen=True)
class StoredItem:
    item_id: str
    access_token: str
    institution_id: str | None
    institution_name: str | None
    products: list[str]
    available_products: list[str]
    cursor: str | None
    created_at: str
    updated_at: str
    removed_at: str | None


class PlaidStore:
    def __init__(self, database_path: Path, cipher: TokenCipher):
        self.database_path = database_path.expanduser()
        _ensure_private_directory(self.database_path.parent)
        self.cipher = cipher
        self._init_db()
        _chmod_private(self.database_path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.database_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self) -> None:
        with sqlite3.connect(self.database_path) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS items (
                  item_id TEXT PRIMARY KEY,
                  access_token_ciphertext TEXT NOT NULL,
                  institution_id TEXT,
                  institution_name TEXT,
                  products_json TEXT NOT NULL DEFAULT '[]',
                  available_products_json TEXT NOT NULL DEFAULT '[]',
                  cursor TEXT,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  removed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS accounts (
                  item_id TEXT NOT NULL,
                  account_id TEXT NOT NULL,
                  data_ciphertext TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  PRIMARY KEY (item_id, account_id),
                  FOREIGN KEY (item_id) REFERENCES items(item_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS transactions (
                  item_id TEXT NOT NULL,
                  transaction_id TEXT NOT NULL,
                  data_ciphertext TEXT NOT NULL,
                  removed INTEGER NOT NULL DEFAULT 0,
                  updated_at TEXT NOT NULL,
                  PRIMARY KEY (item_id, transaction_id),
                  FOREIGN KEY (item_id) REFERENCES items(item_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS sync_runs (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  item_id TEXT,
                  started_at TEXT NOT NULL,
                  finished_at TEXT,
                  added_count INTEGER NOT NULL DEFAULT 0,
                  modified_count INTEGER NOT NULL DEFAULT 0,
                  removed_count INTEGER NOT NULL DEFAULT 0,
                  status TEXT NOT NULL,
                  error TEXT
                );

                CREATE TABLE IF NOT EXISTS product_snapshots (
                  item_id TEXT NOT NULL,
                  product TEXT NOT NULL,
                  data_ciphertext TEXT NOT NULL,
                  updated_at TEXT NOT NULL,
                  PRIMARY KEY (item_id, product),
                  FOREIGN KEY (item_id) REFERENCES items(item_id) ON DELETE CASCADE
                );
                """
            )

    def _encrypt_json(self, value: Any) -> str:
        return self.cipher.encrypt_text(json.dumps(value, sort_keys=True, separators=(",", ":")))

    def _decrypt_json(self, value: str) -> Any:
        return json.loads(self.cipher.decrypt_text(value))

    def save_item(
        self,
        *,
        item_id: str,
        access_token: str,
        institution_id: str | None = None,
        institution_name: str | None = None,
        products: list[str] | None = None,
        available_products: list[str] | None = None,
    ) -> None:
        now = utc_now()
        with self.connect() as conn:
            existing = conn.execute("SELECT created_at FROM items WHERE item_id = ?", (item_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            conn.execute(
                """
                INSERT INTO items (
                  item_id, access_token_ciphertext, institution_id, institution_name,
                  products_json, available_products_json, created_at, updated_at, removed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
                ON CONFLICT(item_id) DO UPDATE SET
                  access_token_ciphertext=excluded.access_token_ciphertext,
                  institution_id=excluded.institution_id,
                  institution_name=excluded.institution_name,
                  products_json=excluded.products_json,
                  available_products_json=excluded.available_products_json,
                  updated_at=excluded.updated_at,
                  removed_at=NULL
                """,
                (
                    item_id,
                    self.cipher.encrypt_text(access_token),
                    institution_id,
                    institution_name,
                    json.dumps(products or []),
                    json.dumps(available_products or []),
                    created_at,
                    now,
                ),
            )

    def list_items(self, *, include_removed: bool = False) -> list[StoredItem]:
        query = "SELECT * FROM items"
        if not include_removed:
            query += " WHERE removed_at IS NULL"
        query += " ORDER BY created_at"
        with self.connect() as conn:
            rows = conn.execute(query).fetchall()
        return [self._row_to_item(row) for row in rows]

    def get_item(self, item_id: str) -> StoredItem:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM items WHERE item_id = ? AND removed_at IS NULL", (item_id,)
            ).fetchone()
        if not row:
            raise KeyError(f"Unknown Plaid item_id: {item_id}")
        return self._row_to_item(row)

    def _row_to_item(self, row: sqlite3.Row) -> StoredItem:
        return StoredItem(
            item_id=row["item_id"],
            access_token=self.cipher.decrypt_text(row["access_token_ciphertext"]),
            institution_id=row["institution_id"],
            institution_name=row["institution_name"],
            products=json.loads(row["products_json"] or "[]"),
            available_products=json.loads(row["available_products_json"] or "[]"),
            cursor=row["cursor"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            removed_at=row["removed_at"],
        )

    def update_item_cursor(self, item_id: str, cursor: str | None) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE items SET cursor = ?, updated_at = ? WHERE item_id = ?",
                (cursor, utc_now(), item_id),
            )

    def rotate_item_access_token(self, item_id: str, new_access_token: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE items SET access_token_ciphertext = ?, updated_at = ? WHERE item_id = ?",
                (self.cipher.encrypt_text(new_access_token), utc_now(), item_id),
            )

    def mark_item_removed(self, item_id: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE items SET removed_at = ?, updated_at = ? WHERE item_id = ?",
                (utc_now(), utc_now(), item_id),
            )

    def upsert_accounts(self, item_id: str, accounts: list[dict[str, Any]]) -> None:
        now = utc_now()
        with self.connect() as conn:
            for account in accounts:
                conn.execute(
                    """
                    INSERT INTO accounts (item_id, account_id, data_ciphertext, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(item_id, account_id) DO UPDATE SET
                      data_ciphertext=excluded.data_ciphertext,
                      updated_at=excluded.updated_at
                    """,
                    (item_id, account["account_id"], self._encrypt_json(account), now),
                )

    def list_accounts(self, item_id: str | None = None) -> list[dict[str, Any]]:
        query = """
            SELECT accounts.*
            FROM accounts
            JOIN items ON items.item_id = accounts.item_id
            WHERE items.removed_at IS NULL
        """
        params: tuple[Any, ...] = ()
        if item_id:
            query += " AND accounts.item_id = ?"
            params = (item_id,)
        query += " ORDER BY accounts.updated_at DESC"
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        accounts = []
        for row in rows:
            account = self._decrypt_json(row["data_ciphertext"])
            account["_item_id"] = row["item_id"]
            accounts.append(account)
        return accounts

    def upsert_transactions(self, item_id: str, transactions: list[dict[str, Any]]) -> None:
        now = utc_now()
        with self.connect() as conn:
            for transaction in transactions:
                conn.execute(
                    """
                    INSERT INTO transactions (
                      item_id, transaction_id, data_ciphertext, removed, updated_at
                    )
                    VALUES (?, ?, ?, 0, ?)
                    ON CONFLICT(item_id, transaction_id) DO UPDATE SET
                      data_ciphertext=excluded.data_ciphertext,
                      removed=0,
                      updated_at=excluded.updated_at
                    """,
                    (
                        item_id,
                        transaction["transaction_id"],
                        self._encrypt_json(transaction),
                        now,
                    ),
                )

    def mark_transactions_removed(self, item_id: str, removed: list[dict[str, Any]]) -> None:
        now = utc_now()
        with self.connect() as conn:
            for transaction in removed:
                transaction_id = transaction.get("transaction_id")
                if not transaction_id:
                    continue
                conn.execute(
                    """
                    UPDATE transactions
                    SET removed = 1, updated_at = ?
                    WHERE item_id = ? AND transaction_id = ?
                    """,
                    (now, item_id, transaction_id),
                )

    def list_transactions(
        self,
        *,
        item_id: str | None = None,
        include_removed: bool = False,
    ) -> list[dict[str, Any]]:
        clauses = ["items.removed_at IS NULL"]
        params: list[Any] = []
        if item_id:
            clauses.append("transactions.item_id = ?")
            params.append(item_id)
        if not include_removed:
            clauses.append("transactions.removed = 0")

        query = """
            SELECT transactions.*
            FROM transactions
            JOIN items ON items.item_id = transactions.item_id
        """
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY transactions.updated_at DESC"
        with self.connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        transactions = []
        for row in rows:
            transaction = self._decrypt_json(row["data_ciphertext"])
            transaction["_item_id"] = row["item_id"]
            transaction["_removed"] = bool(row["removed"])
            transactions.append(transaction)
        return transactions

    def upsert_product_snapshot(self, item_id: str, product: str, data: dict[str, Any]) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO product_snapshots (item_id, product, data_ciphertext, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(item_id, product) DO UPDATE SET
                  data_ciphertext=excluded.data_ciphertext,
                  updated_at=excluded.updated_at
                """,
                (item_id, product, self._encrypt_json(data), now),
            )

    def list_product_snapshots(
        self,
        product: str,
        *,
        item_id: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT product_snapshots.*
            FROM product_snapshots
            JOIN items ON items.item_id = product_snapshots.item_id
            WHERE items.removed_at IS NULL AND product_snapshots.product = ?
        """
        params: list[Any] = [product]
        if item_id:
            query += " AND product_snapshots.item_id = ?"
            params.append(item_id)
        query += " ORDER BY product_snapshots.updated_at DESC"

        with self.connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()

        snapshots = []
        for row in rows:
            snapshot = self._decrypt_json(row["data_ciphertext"])
            snapshot["_item_id"] = row["item_id"]
            snapshot["_product"] = row["product"]
            snapshot["_updated_at"] = row["updated_at"]
            snapshots.append(snapshot)
        return snapshots

    def start_sync_run(self, item_id: str | None) -> int:
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO sync_runs (item_id, started_at, status)
                VALUES (?, ?, 'running')
                """,
                (item_id, utc_now()),
            )
            return int(cursor.lastrowid)

    def finish_sync_run(
        self,
        run_id: int,
        *,
        status: str,
        added_count: int = 0,
        modified_count: int = 0,
        removed_count: int = 0,
        error: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE sync_runs
                SET finished_at = ?, status = ?, added_count = ?, modified_count = ?,
                    removed_count = ?, error = ?
                WHERE id = ?
                """,
                (
                    utc_now(),
                    status,
                    added_count,
                    modified_count,
                    removed_count,
                    error,
                    run_id,
                ),
            )
