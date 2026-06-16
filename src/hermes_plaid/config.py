"""Configuration loading and validation."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

IMPLEMENTED_PRODUCTS = {"transactions", "liabilities", "investments"}

PLAID_ENVIRONMENTS = {
    "sandbox": "https://sandbox.plaid.com",
    "production": "https://production.plaid.com",
}


class ConfigError(ValueError):
    """Raised when local configuration is missing or unsafe."""


def _split_csv(value: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
    if not value:
        return default
    parts = tuple(part.strip() for part in value.split(",") if part.strip())
    return parts or default


def _optional_int(name: str, default: int | None = None) -> int | None:
    raw = os.getenv(name)
    if raw is None:
        return default
    raw = raw.strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc


def _path_from_env(name: str, default: Path | str) -> Path:
    """Return a path from an environment variable, treating blank values as unset."""

    raw = os.getenv(name)
    value = raw.strip() if raw is not None else ""
    return Path(value or default).expanduser()


def load_env_file(path: Path | None = None) -> None:
    """Load a simple KEY=VALUE env file without overwriting existing values."""

    env_path = path or Path(os.getenv("HERMES_PLAID_ENV_FILE", ".env"))
    if not env_path.exists():
        return
    if env_path.stat().st_mode & 0o077:
        raise ConfigError(f"{env_path} must be private; run chmod 600 {env_path}")

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    plaid_client_id: str
    plaid_secret: str
    plaid_env: str
    plaid_base_url: str
    products: tuple[str, ...]
    transactions_days_requested: int | None
    country_codes: tuple[str, ...]
    client_name: str
    client_user_id: str
    webhook_url: str | None
    redirect_uri: str | None
    home: Path
    database_path: Path
    key_path: Path
    request_timeout_seconds: float
    link_host: str
    link_port: int

    @classmethod
    def from_env(cls, *, require_credentials: bool = True) -> "Settings":
        load_env_file()

        home = _path_from_env("HERMES_PLAID_HOME", "~/.hermes/plaid")
        database_path = _path_from_env("HERMES_PLAID_DATABASE", home / "plaid.sqlite3")
        key_path = _path_from_env("HERMES_PLAID_KEY_FILE", home / "secret.key")

        plaid_env = os.getenv("PLAID_ENV", "sandbox").strip().lower()
        if plaid_env not in PLAID_ENVIRONMENTS:
            raise ConfigError(
                f"PLAID_ENV must be one of {sorted(PLAID_ENVIRONMENTS)}, got {plaid_env!r}"
            )

        products = _split_csv(os.getenv("PLAID_PRODUCTS"), ("transactions",))
        unsupported = sorted(set(products) - IMPLEMENTED_PRODUCTS)
        if unsupported:
            raise ConfigError(
                "Refusing Plaid products that do not have implemented Hermes tools yet: "
                + ", ".join(unsupported)
            )

        transactions_days_requested = _optional_int("PLAID_TRANSACTIONS_DAYS_REQUESTED", 730)
        if transactions_days_requested is not None and not 1 <= transactions_days_requested <= 730:
            raise ConfigError("PLAID_TRANSACTIONS_DAYS_REQUESTED must be between 1 and 730")

        country_codes = _split_csv(os.getenv("PLAID_COUNTRY_CODES"), ("US",))
        if any(len(code) != 2 or not code.isalpha() for code in country_codes):
            raise ConfigError("PLAID_COUNTRY_CODES must be ISO-3166 alpha-2 codes like US,CA")

        client_id = os.getenv("PLAID_CLIENT_ID", "").strip()
        secret = os.getenv("PLAID_SECRET", "").strip()
        if require_credentials and (not client_id or not secret):
            raise ConfigError("PLAID_CLIENT_ID and PLAID_SECRET are required")

        redirect_uri = os.getenv("PLAID_REDIRECT_URI") or None
        if redirect_uri:
            parsed_redirect = urlparse(redirect_uri)
            if parsed_redirect.query or parsed_redirect.fragment:
                raise ConfigError("PLAID_REDIRECT_URI must not include query parameters or fragments")
            if plaid_env == "production" and parsed_redirect.scheme != "https":
                raise ConfigError("PLAID_REDIRECT_URI must use https in production")

        link_host = os.getenv("HERMES_PLAID_LINK_HOST", "127.0.0.1").strip()
        if link_host not in {"127.0.0.1", "localhost"}:
            raise ConfigError(
                "HERMES_PLAID_LINK_HOST must stay bound to localhost; put VPN/proxy policy outside it"
            )

        try:
            link_port = int(os.getenv("HERMES_PLAID_LINK_PORT", "8765"))
        except ValueError as exc:
            raise ConfigError("HERMES_PLAID_LINK_PORT must be an integer") from exc

        return cls(
            plaid_client_id=client_id,
            plaid_secret=secret,
            plaid_env=plaid_env,
            plaid_base_url=PLAID_ENVIRONMENTS[plaid_env],
            products=products,
            transactions_days_requested=transactions_days_requested,
            country_codes=country_codes,
            client_name=os.getenv("PLAID_CLIENT_NAME", "Hermes Finance").strip()
            or "Hermes Finance",
            client_user_id=os.getenv("HERMES_PLAID_CLIENT_USER_ID", "hermes-local-user").strip()
            or "hermes-local-user",
            webhook_url=os.getenv("PLAID_WEBHOOK_URL") or None,
            redirect_uri=redirect_uri,
            home=home,
            database_path=database_path,
            key_path=key_path,
            request_timeout_seconds=float(os.getenv("HERMES_PLAID_TIMEOUT_SECONDS", "30")),
            link_host=link_host,
            link_port=link_port,
        )
