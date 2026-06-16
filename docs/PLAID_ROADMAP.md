# Plaid Roadmap

This integration currently implements a conservative personal-finance MVP:

- Link token creation and public-token exchange for connecting Items.
- Accounts and balances for linked Items.
- Cursor-based Transactions Sync.
- Liabilities snapshots.
- Investment holdings and investment transaction reads.
- Local transaction search and spending summaries.
- Sandbox Item creation for development only.

The supported Plaid products are Transactions, Investments, and Liabilities. The project is intended
for private/VPN-only use and is not a public hosted service.

## Near Term

1. Link update mode
   - Repair `ITEM_LOGIN_REQUIRED`.
   - Refresh expiring consent or OAuth permissions.
   - Request access to new accounts from an existing institution.

2. Webhook receiver
   - Persist webhook events quickly and return 2xx.
   - Verify Plaid webhook signatures before trusting events.
   - Trigger background transaction sync outside the request path.

3. Recurring transaction analysis
   - Use the configured Transactions history window; `730` days is the default for this single-user setup.
   - Detect subscriptions, recurring income, and bill cadence from synced transactions.
   - Add alerting prompts for changed or unexpected recurring charges.

## Later Product Additions

Do not enable these products in `PLAID_PRODUCTS` until the matching tools, storage, redaction, tests,
and Hermes skill guidance exist.

1. Identity
   - Product: `identity`.
   - Intentionally unsupported unless account-owner verification is needed.
   - Treat names, addresses, emails, and phone numbers as high-sensitivity PII.

2. Auth
   - Product: `auth`.
   - Intentionally unsupported for this read-only assistant unless there is a specific
     non-money-movement need.
   - Never expose raw account or routing numbers to Hermes chat or durable memory.

3. Recurring Transactions add-on
   - Use for richer subscription and income-stream detection if local transaction analysis is not enough.

## Non-Goals

- Payments, transfers, ACH initiation, brokerage transfers, account opening, and trading.
- Multi-user authorization.
- Public internet hosting.
- Warranty for financial decisions, Plaid billing, account linking, data loss, or production
  operations.
