from __future__ import annotations

import threading
from contextlib import contextmanager
from http.server import ThreadingHTTPServer

import httpx

from hermes_plaid import link_server
from hermes_plaid.link_server import LinkHandler


@contextmanager
def running_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), LinkHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_link_server_rejects_post_without_setup_token():
    with running_server() as base_url:
        response = httpx.post(f"{base_url}/api/create_link_token", json={})

    assert response.status_code == 403
    assert response.json()["error"] == "Invalid setup token"


def test_link_server_renders_setup_token_and_security_headers():
    with running_server() as base_url:
        response = httpx.get(f"{base_url}/")

    assert response.status_code == 200
    assert link_server.SETUP_TOKEN in response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_link_server_renders_oauth_return_page():
    with running_server() as base_url:
        response = httpx.get(f"{base_url}/oauth-return?oauth_state_id=state-1")

    assert response.status_code == 200
    assert "receivedRedirectUri" in response.text
    assert "oauth_state_id" in response.text


def test_link_server_accepts_valid_setup_token(monkeypatch):
    class FakeService:
        def create_link_token(self):
            return {"link_token": "link-1"}

    monkeypatch.setattr(link_server, "make_service", lambda: FakeService())

    with running_server() as base_url:
        response = httpx.post(
            f"{base_url}/api/create_link_token",
            json={},
            headers={link_server.CSRF_HEADER: link_server.SETUP_TOKEN},
        )

    assert response.status_code == 200
    assert response.json() == {"link_token": "link-1"}


def test_link_server_rejects_invalid_content_type(monkeypatch):
    class FakeService:
        def exchange_public_token(self, public_token):
            return {"item_id": public_token}

    monkeypatch.setattr(link_server, "make_service", lambda: FakeService())

    with running_server() as base_url:
        response = httpx.post(
            f"{base_url}/api/exchange_public_token",
            content="not-json",
            headers={link_server.CSRF_HEADER: link_server.SETUP_TOKEN},
        )

    assert response.status_code == 400
    assert response.json()["error"] == "Content-Type must be application/json"
