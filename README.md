# Hermes Plaid

Local Plaid integration for Hermes Agent. It exposes bank-account and transaction data to Hermes through a local stdio MCP server, with Plaid access tokens and cached account/transaction payloads encrypted at rest.

This repository is published for source-available personal use. It is not a hosted service, not
designed for public internet deployment, and not run as a contribution-driven public project. The
maintainer does not accept public PRs or contribution requests. The intended deployment is a private
machine reachable only locally or over a private VPN/tailnet.

This project is not financial advice and is not affiliated with Plaid, Hermes, or Nous Research. It
comes with no warranty for financial decisions, Plaid billing or access, account linking outcomes,
data freshness, data completeness, data loss, or local operational mistakes.

## Product Scope

Supported configured Plaid products are:

- Transactions: cursor sync, local transaction search, and spending summaries.
- Investments: holdings and investment transaction reads.
- Liabilities: credit card, mortgage, and student loan liability snapshots.

Account and balance reads are available for linked Items, but they are not a separate configured
Plaid product in this integration.

Intentionally unsupported Plaid products and use cases are:

- Auth: exposes account and routing details that can be used for money movement.
- Identity: exposes account-owner PII that needs separate redaction and privacy review.
- Transfers, payments, brokerage moves, trading, and other money movement: this integration is
  read-oriented and should not initiate financial transactions.

## Architecture

- `hermes-plaid-mcp`: stdio MCP server for Hermes.
- `hermes-plaid-link`: localhost-only Plaid Link setup page for connecting accounts.
- `hermes-plaid`: CLI for status, sandbox item creation, sync, search, and summaries.
- Local storage: encrypted SQLite under `~/.hermes/plaid` by default.

Hermes sees MCP tool names prefixed with the configured server name, for example `mcp_plaid_list_accounts`.

## Quickstart

Start with Plaid Sandbox before connecting live accounts. Detailed setup and Production linking
instructions are in `docs/INSTALL.md`.

```bash
cd <repo-dir>
uv sync --dev
cp .env.example .env
chmod 600 .env
```

Fill in `PLAID_CLIENT_ID` and `PLAID_SECRET` from the Plaid Dashboard. Keep `PLAID_ENV=sandbox` until this has been tested.
The default `PLAID_TRANSACTIONS_DAYS_REQUESTED=730` requests Plaid's maximum initial history for
better long-range spending, income, recurring-payment, and cash-flow analysis. Set it before
connecting an Item.

Create a sandbox Item, sync it, and inspect the local results:

```bash
uv run hermes-plaid sandbox-create-item
uv run hermes-plaid sync
uv run hermes-plaid accounts
uv run hermes-plaid summary --start-date 2026-01-01 --end-date 2026-12-31
```

For manual Link testing in Sandbox:

```bash
uv run hermes-plaid-link --open
```

## Hermes Configuration

Add this to `~/.hermes/config.yaml`:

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

Keep `tools.include` in place. Without a whitelist, Hermes may expose setup and lifecycle tools that
are not intended for normal personal-finance use.

`HERMES_PLAID_ENV_FILE` points the stdio server at the local ignored `.env` file. If you prefer not
to use an env file, pass `PLAID_CLIENT_ID`, `PLAID_SECRET`, and `PLAID_ENV` explicitly in the same
Hermes `env:` block instead.

For production account setup, prefer `uv run hermes-plaid-link --open` so the public token does not
enter chat logs. During sandbox diagnostics, set `HERMES_PLAID_ENABLE_ADMIN_TOOLS=1` before
starting the MCP server, temporarily add one of these tools, then remove it from the whitelist and
unset the flag after the Item is connected:

- `create_link_token`
- `exchange_public_token`
- `create_sandbox_item`

Optional lifecycle tools exist but are not in the default whitelist:

- `rotate_access_token`
- `remove_item`

An optional Hermes skill template lives at
`docs/hermes-skills/plaid-finance-manager/SKILL.md`. Use it for a dedicated finance profile or
external skill directory so Hermes has privacy rules and finance workflows available when it uses
this MCP server.

The Plaid product roadmap and non-goals are documented in `docs/PLAID_ROADMAP.md`. The pre-public
release checklist is in `docs/RELEASE.md`.

For Production OAuth institutions, set `PLAID_REDIRECT_URI` to a registered HTTPS `/oauth-return`
URL that is reachable only from your private environment. `docs/INSTALL.md` includes an optional
Tailscale Serve example; another private HTTPS reverse proxy or tunnel can be used instead.

## Useful Prompts

- "Use Plaid to sync my latest transactions and summarize spending this month."
- "List my accounts and current balances."
- "Show the 25 largest transactions last month."
- "Group my restaurant spending by merchant for the last 90 days."
- "Show my investment holdings and current brokerage balances."
- "List my loan and credit liabilities with due dates and minimum payments."

## Tests

```bash
uv run pytest
```

The unit tests use mocked Plaid responses and do not require live Plaid credentials.

## Sources

- Hermes MCP docs: https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp
- Hermes MCP guide: https://hermes-agent.nousresearch.com/docs/guides/use-mcp-with-hermes
- Plaid Link docs: https://plaid.com/docs/link/
- Plaid Quickstart: https://plaid.com/docs/quickstart/
- Plaid Accounts API: https://plaid.com/docs/api/accounts/
- Plaid Transactions Sync API: https://plaid.com/docs/api/products/transactions/
- Plaid Investments API: https://plaid.com/docs/api/products/investments/
- Plaid Liabilities API: https://plaid.com/docs/api/products/liabilities/
- Plaid Interactive Brokers - US coverage: https://plaid.com/institutions/interactive-brokers-us/
- Plaid Sandbox docs: https://plaid.com/docs/sandbox/
