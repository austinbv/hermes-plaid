---
name: plaid-finance-manager
description: Use the local Hermes Plaid MCP server for read-only personal finance analysis.
version: 0.1.0
metadata:
  hermes:
    tags: [finance, plaid, mcp]
    category: personal-finance
---
# Plaid Finance Manager

## When To Use

Use this skill when the user asks Hermes to inspect or analyze personal finance data through the
local Plaid MCP server, including bank accounts, balances, transactions, spending, income, cash flow,
merchants, categories, investment holdings, investment transactions, credit liabilities, mortgages,
student loans, budget progress, or recurring personal finance routines.

## Safety Rules

- Treat Plaid data as sensitive financial data even when running on a private VPN.
- Use only read-oriented tools during normal conversations: `status`, `list_items`,
  `refresh_accounts`, `list_accounts`, `sync_transactions`, `search_transactions`, and
  `spending_summary`, `refresh_liabilities`, `list_liabilities`, `refresh_investment_holdings`,
  `list_investment_holdings`, and `list_investment_transactions`.
- Do not ask the user to paste Plaid public tokens, access tokens, client secrets, account numbers,
  routing numbers, or raw authorization data into chat.
- Do not store Plaid access tokens, public tokens, link tokens, account IDs, transaction IDs,
  account balances, or merchant-level transaction details in durable memory.
- Durable memory may store user-approved preferences such as budget categories, reporting cadence,
  savings goals, alert thresholds, and preferred account nicknames.
- Get explicit user confirmation before using setup or lifecycle tools: `create_link_token`,
  `exchange_public_token`, `create_sandbox_item`, `rotate_access_token`, or `remove_item`.
- Never recommend or perform payments, transfers, brokerage transfers, trades, account opening,
  account closing, or debt actions through this integration. It is an analysis assistant, not a
  money-movement system.
- Keep Plaid Link setup out of normal chat transcripts. Hermes may start the local Link server and
  Tailscale Serve when following `docs/INSTALL.md`, but the browser page should complete Link and
  exchange public tokens locally.

## Procedure

1. Start with `status` to confirm the Plaid environment and configured Items.
2. Run `sync_transactions` before time-sensitive spending, income, or merchant analysis.
3. Use `list_accounts` when the question depends on account type, balance, or account selection.
4. Use `search_transactions` for specific merchants, date windows, amount ranges, and audits.
5. Use `spending_summary` for category, merchant, and account rollups.
6. Use `refresh_investment_holdings` and `list_investment_holdings` for brokerage and retirement
   account views.
7. Use `refresh_liabilities` and `list_liabilities` for credit card, mortgage, and student loan
   views.
8. State date ranges and whether data is sandbox, production, cached, or freshly synced.
9. When reporting insights, aggregate by default. Show individual transactions only when the user
   asks for transaction-level detail.

## Useful Workflows

- Daily: sync transactions, identify unusual large transactions, and report cash flow changes.
- Weekly: summarize spend by category and merchant, compare against user-approved budget targets,
  and flag recurring subscriptions.
- Monthly: summarize income, spending, net cash flow, top categories, top merchants, and accounts
  needing attention.
- Tax prep: search by merchant, category, date range, and amount; produce a review list rather than
  claiming tax advice.

## Verification

- Confirm MCP tool calls return JSON without Plaid secrets or raw access tokens.
- Confirm totals include the full matching date range, not only the first search page.
- Confirm user-facing answers include the date range and the sync freshness when relevant.
- Confirm `.env` is private and no Plaid client secret, public token, access token, or Link token is
  written to tracked files or chat.
- Confirm Production OAuth starts from the registered private HTTPS origin, not `http://127.0.0.1`,
  so Plaid Link can reuse browser storage during OAuth return. If Tailscale Serve or another proxy
  is used, confirm only the operator performing setup can load the setup page.
