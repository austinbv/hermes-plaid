"""Local Plaid Link setup server.

This intentionally binds to localhost. It exists only to complete Plaid Link and
exchange the short-lived public token into the encrypted local store.
"""

from __future__ import annotations

import argparse
import json
import secrets
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .config import ConfigError, Settings
from .plaid_client import PlaidAPIError
from .service import make_service

CSRF_HEADER = "X-Hermes-Plaid-Setup-Token"
MAX_JSON_BODY_BYTES = 16 * 1024
SETUP_TOKEN = secrets.token_urlsafe(32)

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="setup-token" content="__SETUP_TOKEN__">
  <title>Hermes Plaid Link</title>
  <script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
  <style>
    :root { color-scheme: light dark; font-family: system-ui, -apple-system, BlinkMacSystemFont, sans-serif; }
    body { max-width: 720px; margin: 48px auto; padding: 0 20px; line-height: 1.5; }
    button { font: inherit; padding: 10px 14px; border-radius: 6px; border: 1px solid #777; cursor: pointer; }
    pre { white-space: pre-wrap; border: 1px solid #777; border-radius: 6px; padding: 12px; }
  </style>
</head>
<body>
  <h1>Hermes Plaid Link</h1>
  <p>This local page connects one bank Item to the encrypted Hermes Plaid store.</p>
  <button id="connect" disabled>Connect account</button>
  <pre id="status">Creating link token...</pre>
  <script>
    const statusEl = document.getElementById("status");
    const button = document.getElementById("connect");
    const setupToken = document.querySelector('meta[name="setup-token"]').content;
    const oauthReturn = new URLSearchParams(window.location.search).has("oauth_state_id");
    const linkTokenStorageKey = "hermes_plaid_link_token";
    function show(value) { statusEl.textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2); }
    async function post(path, body) {
      const res = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "__CSRF_HEADER__": setupToken },
        body: JSON.stringify(body || {})
      });
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(JSON.stringify(data));
      return data;
    }
    async function exchange(public_token) {
      show("Exchanging public token...");
      const result = await post("/api/exchange_public_token", { public_token });
      localStorage.removeItem(linkTokenStorageKey);
      show({ connected: true, result });
    }
    async function main() {
      let linkToken = localStorage.getItem(linkTokenStorageKey);
      if (!linkToken) {
        const token = await post("/api/create_link_token");
        linkToken = token.link_token;
        localStorage.setItem(linkTokenStorageKey, linkToken);
      }
      const config = {
        token: linkToken,
        onSuccess: async (public_token, metadata) => exchange(public_token),
        onExit: (err, metadata) => show({ exited: true, err, metadata }),
      };
      if (oauthReturn) {
        config.receivedRedirectUri = window.location.href;
      }
      const handler = Plaid.create({
        ...config,
      });
      button.disabled = false;
      button.onclick = () => handler.open();
      if (oauthReturn) {
        show("Completing OAuth...");
        handler.open();
      } else {
        show("Ready. Click Connect account.");
      }
    }
    main().catch((err) => show(String(err)));
  </script>
</body>
</html>
"""


class LinkHandler(BaseHTTPRequestHandler):
    server_version = "HermesPlaidLink/0.1"

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status.value)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("Content-Type must be application/json")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Content-Length must be an integer") from exc
        if length > MAX_JSON_BODY_BYTES:
            raise ValueError("JSON body is too large")
        if length <= 0:
            return {}
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON body") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON body must be an object")
        return payload

    def _has_setup_token(self) -> bool:
        supplied = self.headers.get(CSRF_HEADER, "")
        return secrets.compare_digest(supplied, SETUP_TOKEN)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path not in {"/", "/oauth-return"}:
            self.send_error(HTTPStatus.NOT_FOUND.value)
            return
        html = INDEX_HTML.replace("__SETUP_TOKEN__", SETUP_TOKEN).replace("__CSRF_HEADER__", CSRF_HEADER)
        body = html.encode("utf-8")
        self.send_response(HTTPStatus.OK.value)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        try:
            if not self._has_setup_token():
                self._send_json({"error": "Invalid setup token"}, HTTPStatus.FORBIDDEN)
                return
            service = make_service()
            if self.path == "/api/create_link_token":
                self._send_json(service.create_link_token())
                return
            if self.path == "/api/exchange_public_token":
                payload = self._read_json()
                public_token = payload.get("public_token")
                if not public_token:
                    self._send_json({"error": "public_token is required"}, HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(service.exchange_public_token(public_token))
                return
            self.send_error(HTTPStatus.NOT_FOUND.value)
        except PlaidAPIError as exc:
            self._send_json({"error": exc.safe_dict()}, HTTPStatus.BAD_GATEWAY)
        except (ConfigError, ValueError, KeyError) as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Hermes Plaid Link setup page.")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--open", action="store_true", help="Open the setup page in your browser.")
    args = parser.parse_args()

    settings = Settings.from_env()
    host = args.host or settings.link_host
    port = args.port or settings.link_port
    if host not in {"127.0.0.1", "localhost"}:
        raise SystemExit("The Link setup server only binds to localhost.")

    server = ThreadingHTTPServer((host, port), LinkHandler)
    url = f"http://{host}:{port}/"
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    print(f"Hermes Plaid Link setup server listening on {url}")
    print("Press Ctrl-C after your account is connected.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
