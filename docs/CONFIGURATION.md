# Configuration

All settings are read from environment variables. A local `.env` file is loaded if present. Keep it
owner-readable only:

```bash
chmod 600 .env
```

| Variable | Default | Notes |
| --- | --- | --- |
| `PLAID_CLIENT_ID` | required | Plaid Dashboard client ID |
| `PLAID_SECRET` | required | Plaid Sandbox or Production secret |
| `PLAID_ENV` | `sandbox` | `sandbox` or `production` |
| `HERMES_PLAID_ENV_FILE` | `.env` | Optional path to the env file loaded by the MCP server |
| `PLAID_PRODUCTS` | `transactions` | Supported read-only products; set `transactions,investments,liabilities` to enable every implemented product |
| `PLAID_TRANSACTIONS_DAYS_REQUESTED` | `730` | Initial Transactions history requested in Link; set blank to use Plaid's default |
| `PLAID_COUNTRY_CODES` | `US` | Comma-separated ISO country codes |
| `PLAID_CLIENT_NAME` | `Hermes Finance` | Shown in Plaid Link |
| `HERMES_PLAID_ENABLE_ADMIN_TOOLS` | unset / `0` | Set to `1` only while intentionally exposing setup/lifecycle MCP tools |
| `HERMES_PLAID_CLIENT_USER_ID` | `hermes-local-user` | Stable non-PII ID |
| `PLAID_WEBHOOK_URL` | unset | Optional webhook URL |
| `PLAID_REDIRECT_URI` | unset | Optional OAuth redirect URI |
| `HERMES_PLAID_HOME` | `~/.hermes/plaid` | Local state directory |
| `HERMES_PLAID_DATABASE` | `$HERMES_PLAID_HOME/plaid.sqlite3` | SQLite database |
| `HERMES_PLAID_KEY_FILE` | `$HERMES_PLAID_HOME/secret.key` | Fernet key |
| `HERMES_PLAID_LINK_HOST` | `127.0.0.1` | Must be localhost |
| `HERMES_PLAID_LINK_PORT` | `8765` | Local setup page port |

Supported Plaid products are Transactions, Investments, and Liabilities. If `PLAID_PRODUCTS` is
unset, the code requests only Transactions; set `transactions,investments,liabilities` explicitly to
enable every implemented product. `auth` and `identity` remain intentionally rejected. Auth can
expose account/routing details used for money movement, and Identity exposes account-owner PII.
Transfers, payments, brokerage moves, trading, and other money movement are also out of scope
because this integration is read-oriented. Add unsupported products only with a separate privacy,
redaction, storage, and tooling review.
