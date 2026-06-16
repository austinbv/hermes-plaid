# Plaid Sandbox

Use Sandbox before connecting live bank data.

## Manual Link

```bash
uv run hermes-plaid-link --open
```

Sandbox credentials are typically:

- username: `user_good`
- password: `pass_good`
- MFA code if prompted: `1234`

## API Shortcut

For automated tests or quick local setup:

```bash
uv run hermes-plaid sandbox-create-item
uv run hermes-plaid sync
uv run hermes-plaid accounts
```

This uses Plaid's Sandbox-only `/sandbox/public_token/create` endpoint and then performs the same public-token exchange as Link.

`PLAID_TRANSACTIONS_DAYS_REQUESTED` affects Link token creation for newly linked Items. For a
single-user personal finance manager, `730` days is the default here so Hermes has the maximum
Plaid-supported history for spending, income, recurring-payment, and cash-flow analysis. Set it
before connecting an Item; Plaid does not let this value be changed for Transactions after the
product is added to an Item.

## Webhooks

This project does not require webhooks for the first personal setup. You can still set `PLAID_WEBHOOK_URL` before creating a Link token if you want Plaid transaction update notifications.

Webhook receivers should persist the event quickly and return a 2xx response. Do transaction sync work outside the receiver path.
