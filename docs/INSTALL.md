# Install And Production Linking

This is the operational runbook for installing the Hermes Plaid integration on the same host as
Hermes, then linking real Plaid Production accounts. Start with Plaid Sandbox before using
Production credentials.

This project is intended for private, VPN-only or localhost-only deployment. Public internet hosting
is out of scope. Production Plaid access can affect Plaid billing and will link real financial
accounts; verify your Plaid account terms, enabled products, and pricing before proceeding.

## Install

From the repo directory on the Hermes host:

```bash
uv sync
cp .env.example .env
chmod 600 .env
```

Edit `.env`:

```env
PLAID_ENV=sandbox
PLAID_CLIENT_ID=...
PLAID_SECRET=...

PLAID_PRODUCTS=transactions,investments,liabilities
PLAID_TRANSACTIONS_DAYS_REQUESTED=730
HERMES_PLAID_ENABLE_ADMIN_TOOLS=0

PLAID_REDIRECT_URI=https://<private-https-host>/oauth-return
HERMES_PLAID_LINK_HOST=127.0.0.1
HERMES_PLAID_LINK_PORT=8765
```

Keep `PLAID_ENV=sandbox` while following `docs/PLAID_SANDBOX.md`. Change it to `production` only
after sandbox sync works and you are ready to link real accounts.

Keep `auth` and `identity` out of `PLAID_PRODUCTS` unless dedicated tools and redaction are added.
Transfers, payments, brokerage moves, trading, and other money movement are intentionally unsupported.

## Hermes MCP Config

Add this to `~/.hermes/config.yaml`, replacing `<repo-dir>` with the absolute path where this repo
was cloned on the Hermes host:

```yaml
mcp_servers:
  plaid:
    command: "uv"
    args:
      - "--directory"
      - "<repo-dir>"
      - "run"
      - "hermes-plaid-mcp"
    env:
      HERMES_PLAID_ENV_FILE: "<repo-dir>/.env"
    connect_timeout: 30
    timeout: 120
    supports_parallel_tool_calls: false
    tools:
      include:
        - status
        - list_items
        - refresh_accounts
        - list_accounts
        - sync_transactions
        - search_transactions
        - spending_summary
        - refresh_liabilities
        - list_liabilities
        - refresh_investment_holdings
        - list_investment_holdings
        - list_investment_transactions
      prompts: false
      resources: false
```

Restart Hermes or run `/reload-mcp`.

## Plaid Dashboard

Before linking real accounts:

- Confirm Production access is enabled.
- Enable Transactions, Investments, and Liabilities.
- Confirm expected Plaid billing for those Production products.
- Register this redirect URI:

```text
https://<private-https-host>/oauth-return
```

Plaid Production redirect URIs must use HTTPS. Sandbox permits HTTP localhost for testing, but
Production does not.

## Production Link With Private HTTPS

Use a private HTTPS origin that can reach the localhost-only Link server. Tailscale Serve is one
convenient option for a tailnet-hosted setup, but it is optional. Any private VPN-only reverse proxy
or tunnel that provides the same registered HTTPS origin can work. The proxy must restrict access to
the operator performing setup; any user who can load the setup page can receive the process setup
token and initiate Plaid Link for that process.

Start the local Link server on the Hermes host:

```bash
uv run hermes-plaid-link --host 127.0.0.1 --port 8765
```

Optional Tailscale Serve example: in another shell on the same host, expose it over tailnet HTTPS:

```bash
tailscale serve --bg --https=443 http://127.0.0.1:8765
tailscale serve status
```

For that Tailscale Serve example, open this URL from a browser connected to your tailnet:

```text
https://your-hermes-host.<your-tailnet>.ts.net/
```

Start Plaid Link from the private HTTPS URL, not `http://127.0.0.1:8765`, so Plaid OAuth can
return to the same browser origin and reuse the Link token from browser storage.

Use Tailscale Funnel only if the browser completing Link cannot join the tailnet. Funnel exposes the
setup page publicly, so it is outside the normal private deployment model and should be stopped
immediately after linking.

## Verify

Run local checks:

```bash
uv run hermes-plaid status
uv run hermes-plaid items
uv run hermes-plaid accounts
uv run hermes-plaid sync
uv run hermes-plaid summary
uv run hermes-plaid refresh-investment-holdings
uv run hermes-plaid investment-holdings
uv run hermes-plaid refresh-liabilities
uv run hermes-plaid liabilities
```

Then test from Hermes:

- "Use Plaid to list my linked accounts."
- "Sync my latest transactions and summarize spending this month."
- "Show my investment holdings."
- "List my liabilities and upcoming due dates."

## Shutdown Setup Surface

After linking, stop `hermes-plaid-link`. If Tailscale Serve is only needed for setup, reset or stop
the Serve configuration as well.

Do not paste Plaid public tokens, Link tokens, access tokens, or client secrets into chat.
Keep backups of the SQLite database and key together, and test restore procedures before relying on
the data for any financial review. This project provides no warranty against local data loss.
