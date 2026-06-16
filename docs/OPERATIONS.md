# Operations

## Daily Use

```bash
uv run hermes-plaid sync
uv run hermes-plaid summary
```

From Hermes:

- "Sync my Plaid transactions."
- "Summarize spending for the last 30 days."
- "Find transactions at Costco this year."

## Account Connection

Use `uv run hermes-plaid-link --open` only while connecting or repairing an Item, then stop it with
Ctrl-C. The server binds to localhost and requires a setup token embedded in the page for JSON POSTs,
so automated calls should use the CLI or MCP setup tools instead of calling Link server endpoints
directly.

## Production OAuth With Private HTTPS

Plaid Production redirect URIs must use HTTPS. For a single-user private setup, Tailscale Serve can
put a valid HTTPS `*.ts.net` URL in front of the localhost-only Link server without exposing it
outside your tailnet. Tailscale Serve is optional; another private HTTPS reverse proxy or VPN-only
tunnel can be used if it preserves the registered browser origin.

Restrict the private HTTPS origin to the operator performing setup. The setup token is embedded in
the page so local JSON POSTs can be protected from unrelated browser pages, but anyone who can load
the page can receive that token for the running process.

The full install and Production linking runbook is in `docs/INSTALL.md`; this section is the short
operational reference.

1. Choose and register a private HTTPS origin. If using Tailscale Serve, enable HTTPS certificates
   for the tailnet if Tailscale prompts for it.
2. Register this Plaid redirect URI in the Plaid Dashboard:

```text
https://<private-https-host>/oauth-return
```

3. Set the exact same value in `.env`:

```env
PLAID_REDIRECT_URI=https://<private-https-host>/oauth-return
```

4. Start the local Link server on your Hermes host:

```bash
uv run hermes-plaid-link --host 127.0.0.1 --port 8765
```

5. Optional Tailscale Serve example: in another shell on your Hermes host, proxy it through your
   tailnet:

```bash
tailscale serve --bg --https=443 http://127.0.0.1:8765
tailscale serve status
```

6. For that Tailscale Serve example, open the HTTPS URL in a browser connected to your tailnet:

```text
https://your-hermes-host.<your-tailnet>.ts.net/
```

Start Plaid Link from the private HTTPS URL, not from `http://127.0.0.1:8765`, so the OAuth return
page can reuse the same browser storage and finish the Link flow.

Use Tailscale Funnel instead of Serve only if the browser completing Plaid Link is not on your
tailnet. Funnel exposes the setup page publicly, so it is outside the normal private deployment
model and should be stopped immediately after linking.

## Cursor Recovery

Plaid `/transactions/sync` uses a per-Item cursor. The service updates the stored cursor only after a full sync page loop succeeds.

If sync repeatedly fails with a cursor-related error, inspect the Item in the Plaid Dashboard. As a last resort, clear the cursor in SQLite and resync the desired history window.

## Backups

Back up these together:

- `~/.hermes/plaid/plaid.sqlite3`
- `~/.hermes/plaid/secret.key`

The database cannot be decrypted without the key.

This project provides no warranty against local data loss. Test backup and restore steps before
depending on the local history for financial review.

## Account Login Required

If Plaid marks an Item as requiring login repair, use Plaid Link update mode in a future enhancement. For now, reconnecting through Link or removing/re-adding the Item is the manual recovery path.
