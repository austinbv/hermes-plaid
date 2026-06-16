"""Encryption helpers for local Plaid data."""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class CryptoError(RuntimeError):
    """Raised when encrypted local data cannot be decrypted."""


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


class TokenCipher:
    def __init__(self, key_path: Path):
        self.key_path = key_path.expanduser()
        _ensure_private_directory(self.key_path.parent)
        self._fernet = Fernet(self._load_or_create_key())

    def _load_or_create_key(self) -> bytes:
        if self.key_path.exists():
            key = self.key_path.read_bytes().strip()
            _chmod_private(self.key_path)
            return key

        key = Fernet.generate_key()
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(self.key_path, flags, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(key)
        _chmod_private(self.key_path)
        return key

    def encrypt_text(self, value: str) -> str:
        return self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt_text(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise CryptoError("Unable to decrypt local Plaid data with the configured key") from exc
