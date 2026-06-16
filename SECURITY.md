# Security

This integration handles financial data. Treat the local machine, the Hermes runtime, the Plaid Dashboard account, the encryption key file, and the SQLite database as sensitive.

## Reporting Vulnerabilities

Do not report suspected vulnerabilities in public GitHub issues, pull requests,
or discussions.

For security reports, email `austinbv@gmail.com` with:

- A short description of the issue and likely impact.
- The affected component, command, endpoint, or configuration.
- Reproduction steps or proof-of-concept details, if safe to share.
- Whether any Plaid credentials, access tokens, account data, transaction data,
  exports, logs, or SQLite databases may have been exposed.

Please avoid sending live Plaid secrets, raw access tokens, full financial
exports, or unredacted logs. Redact account numbers, transaction descriptions,
names, addresses, tokens, and credentials wherever possible.

This is a small personal project. There is no bug bounty program, paid reward,
formal SLA, or guaranteed fix timeline. Reports will be reviewed on a
best-effort basis.

## Supported Use

The intended deployment is a trusted host reachable only through localhost or a
private VPN. Public internet hosting, multi-user deployments, broad network
exposure, and unmanaged shared machines are outside the supported security
model.

External pull requests are not accepted for this project. If a vulnerability
affects your fork or deployment, you are responsible for patching and operating
that copy.

## Threat Model

Assumptions:

- This is for one user's personal finance assistant.
- It will run on a trusted host reachable only through a VPN or localhost.
- Hermes is allowed to read personal account and transaction data.
- Hermes should not receive Plaid API secrets or raw Plaid access tokens.

Non-goals:

- No payments.
- No transfers.
- No brokerage transfers or Investments Move.
- No Auth or Identity product access in the current implementation.
- No broad public web hosting.
- No multi-user auth system.

## Secrets

Required secrets:

- `PLAID_CLIENT_ID`
- `PLAID_SECRET`
- `~/.hermes/plaid/secret.key`

The Plaid access tokens returned by `/item/public_token/exchange` are encrypted with the local key before storage. The SQLite database and key file are created with private file permissions where the OS allows it.

Do not commit `.env`, SQLite databases, key files, exports, or logs containing financial data.
Keep `.env` owner-readable only, for example with `chmod 600 .env`.

## Data Storage

Stored locally:

- Plaid Item metadata.
- Encrypted Plaid access tokens.
- Encrypted account payloads.
- Encrypted transaction payloads.
- Transaction sync cursors.

Some SQLite metadata remains plaintext so the local store can index and reconcile records: Plaid
Item IDs, institution fields, configured product names, transaction/account IDs used as keys, sync
run metadata, and product snapshot labels. Treat the SQLite database as sensitive even though Plaid
access tokens and cached payload blobs are encrypted.

The service decrypts data in-process to answer Hermes tool calls. Tool outputs intentionally omit Plaid access tokens and Plaid API credentials.

Encryption at rest protects against accidental database disclosure, not full same-user compromise:
the Fernet key and SQLite database are both local files by default. Parent state directories are
created with private permissions where the OS allows it.

## Network Boundary

`hermes-plaid-mcp` uses stdio and has no listening socket.

`hermes-plaid-link` binds only to `127.0.0.1` or `localhost`. It is a setup page for Plaid Link and should be stopped after account linking.

The setup page embeds a per-process setup token and requires that token on local JSON POST requests. This reduces localhost CSRF risk from unrelated browser pages while still keeping the setup flow simple.

If you put this behind a VPN or private HTTPS proxy, keep TLS, firewall policy, authentication, and
ACLs outside this process. Any private-network user who can load the setup page can receive the
per-process setup token and start Link setup for that process. Restrict the route to the one operator
performing setup, stop the server immediately after linking, and do not bind the setup server to
`0.0.0.0`.

## Logging

The code avoids logging request bodies and redacts known sensitive keys in errors. Do not add debug logging around Plaid request/response bodies unless you first redact:

- `PLAID_SECRET`
- `client_id`
- `access_token`
- `public_token`
- `link_token`
- account and routing numbers
- raw authorization headers

## Production Guardrails

Start in `PLAID_ENV=sandbox`.

The MCP server registers only read tools by default. Set `HERMES_PLAID_ENABLE_ADMIN_TOOLS=1` only
for intentional setup or lifecycle sessions, and keep Hermes `tools.include` restricted to the tools
needed for that session.

Before switching to `PLAID_ENV=production`:

- Confirm the Plaid Dashboard app use case and redirect URIs.
- Confirm the Hermes MCP whitelist exposes only tools you actually need.
- Back up `~/.hermes/plaid/secret.key` and the SQLite database together, or neither backup will be useful.
- Run `uv run pytest`.
- Run a small Trial/Production sync and inspect the first tool outputs.

## Deletion And Revocation

Use `plaid_remove_item` only when intentionally disconnecting an Item. By default it calls Plaid `/item/remove` and marks the local Item removed.

Use `plaid_rotate_access_token` to rotate an Item access token without relinking.
