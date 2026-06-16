# Hermes Tools

Configure this project as a Hermes MCP server named `plaid`. Hermes registers tools with an `mcp_plaid_` prefix.

Recommended steady-state whitelist:

- `status`
- `list_items`
- `refresh_accounts`
- `list_accounts`
- `sync_transactions`
- `search_transactions`
- `spending_summary`
- `refresh_liabilities`
- `list_liabilities`
- `refresh_investment_holdings`
- `list_investment_holdings`
- `list_investment_transactions`

Keep this whitelist enabled. If `tools.include` is omitted, Hermes can see setup and lifecycle tools
that should not be available during normal personal-finance conversations.

Temporary setup tools:

- `create_link_token`
- `exchange_public_token`
- `create_sandbox_item`

Optional lifecycle tools:

- `rotate_access_token`
- `remove_item`

Setup and lifecycle tools are not registered by the MCP server unless
`HERMES_PLAID_ENABLE_ADMIN_TOOLS=1` is present when `hermes-plaid-mcp` starts. Even then, keep them
out of the steady-state Hermes whitelist and expose them only for the session where they are needed.

## Tool Notes

`create_link_token`

Creates the short-lived token used by Plaid Link. This is normally called by `hermes-plaid-link`, but Hermes can call it for sandbox diagnostics.

`exchange_public_token(public_token)`

Exchanges a short-lived public token returned by Link and stores the resulting access token encrypted locally. Prefer the local Link server for production account setup so the public token does not enter notes or chat logs.

`create_sandbox_item(institution_id="ins_109508")`

Sandbox-only setup shortcut that bypasses Link by using Plaid's Sandbox public-token endpoint.

`sync_transactions(item_id=None, days_requested=None)`

Uses Plaid's cursor-based `/transactions/sync` endpoint. If `item_id` is omitted, all active Items are synced.

`search_transactions(...)`

Searches locally synced transactions. Arguments:

- `start_date`, `end_date`: ISO dates, default to the last 30 days.
- `query`: optional merchant/name substring.
- `account_id`: optional account filter.
- `min_amount`, `max_amount`: Plaid amount bounds.
- `limit`: 1 to 500.

Returns `count` for the number of returned rows and `total_count` for all matching local rows before
the output limit is applied.

`spending_summary(start_date=None, end_date=None, group_by="category")`

Summarizes all matching local transactions, not just the first search page. Positive Plaid transaction
amounts count as spending and negative amounts count as income. `group_by` can be `category`,
`merchant`, or `account`.

`refresh_liabilities(item_id=None)`

Fetches loan and credit liability details for Items linked with the `liabilities` product and stores
an encrypted local snapshot.

`list_liabilities(item_id=None)`

Returns cached liability details without raw account numbers or address blocks. Use this for credit
card due dates/minimum payments, mortgage summaries, and student loan details.

`refresh_investment_holdings(item_id=None, account_ids=None)`

Fetches investment accounts, holdings, and securities for Items linked with the `investments`
product and stores an encrypted local snapshot.

`list_investment_holdings(item_id=None)`

Returns cached investment accounts, holdings, and securities.

`list_investment_transactions(start_date=None, end_date=None, item_id=None, account_ids=None, limit=100)`

Fetches investment transactions for the requested date range. The default start date is one year ago,
and `limit` is bounded to 1-500 returned rows.
