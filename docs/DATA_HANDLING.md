# Data Handling

This project is for private/VPN-only personal use. It is not financial advice and provides no
warranty that Plaid data is complete, current, suitable for financial decisions, or recoverable after
local data loss.

## Stored

- Item IDs and institution metadata.
- Encrypted Plaid access tokens.
- Encrypted account payloads.
- Encrypted transaction payloads.
- Encrypted Liabilities snapshots.
- Encrypted Investment Holdings snapshots.
- Transaction sync cursor per Item.
- Sync run counts and error text.

The SQLite database still contains plaintext operational metadata such as Plaid Item IDs,
institution fields, configured product names, account IDs, transaction IDs, sync run metadata, and
product snapshot labels. Treat the database as sensitive even though access tokens and cached Plaid
payloads are encrypted.

## Returned To Hermes

Account tools return:

- account ID
- name and official name
- mask
- type and subtype
- current, available, and limit balances
- currency code

Transaction tools return:

- transaction ID
- account ID
- dates
- name and merchant
- amount and currency
- pending status
- Plaid category and personal finance category
- payment channel

Liability tools return:

- account IDs and account summary fields
- credit card APRs, due dates, minimum payment, statement, and overdue fields
- mortgage payment, rate, term, maturity, escrow, PMI, and year-to-date fields
- student loan payment, rate, repayment, status, payoff, and year-to-date fields

Investment tools return:

- investment account IDs and account summary fields
- holdings, quantities, cost basis, prices, values, securities, and tickers
- investment transaction IDs, dates, securities, quantities, prices, fees, amounts, and types

## Not Requested Or Returned

- Plaid client secret.
- Plaid access tokens.
- Plaid public tokens after exchange.
- Plaid Link tokens except from the explicit setup tool.
- raw liability account numbers
- liability property or servicer address blocks
- Auth account/routing numbers.
- Identity owner names, emails, phone numbers, or addresses.

## Retention

Data stays local until deleted. Use `remove_item` to remove an Item from Plaid and mark it removed
locally. Removed Items are excluded from default account and transaction reads so Hermes will not
continue reporting disconnected accounts.

The encrypted historical rows are retained for audit/recovery until the SQLite database is deleted
or a future purge tool is added. Delete the SQLite database and key file only if you intentionally
want to discard all local finance history.
