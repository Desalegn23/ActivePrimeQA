"""Shared fixtures.

Where the app under test comes from (``app_server``), in order:

1. ``BASE_URL`` env var: use that server as is (it must serve the app).
2. http://localhost:8080 already serving the app (e.g. ``python -m http.server 8080``
   from the assessment README): reuse it.
3. Port 8080 free: serve ./app there for the session.
4. Port 8080 taken by something else: serve ./app on a free port and warn, so a
   foreign service on 8080 can never be tested by mistake.

Every test gets a fresh browser context from pytest-playwright, so tests are
independent and can run alone, in any order, or in parallel.
"""

from __future__ import annotations

import functools
import os
import socket
import threading
import urllib.request
import warnings
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import Page

from pages import DataQualityApp

APP_DIR = Path(__file__).resolve().parent.parent / "app"
DEFAULT_PORT = 8080
APP_FINGERPRINT = b"GenericCRM"


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:  # keep pytest output clean
        pass


def _serves_app(base_url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{base_url}/index.html", timeout=2) as resp:
            return resp.status == 200 and APP_FINGERPRINT in resp.read()
    except OSError:
        return False


def _start_server(port: int) -> ThreadingHTTPServer:
    handler = functools.partial(_QuietHandler, directory=str(APP_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture(scope="session")
def app_server():
    env_url = os.environ.get("BASE_URL")
    if env_url:
        env_url = env_url.rstrip("/")
        if not _serves_app(env_url):
            pytest.exit(f"BASE_URL={env_url} does not serve the GenericCRM app", returncode=4)
        yield env_url
        return

    default_url = f"http://localhost:{DEFAULT_PORT}"
    if _serves_app(default_url):
        yield default_url
        return

    try:
        server = _start_server(DEFAULT_PORT)
    except OSError:
        server = _start_server(0)  # OS picks a free port
        warnings.warn(
            f"Port {DEFAULT_PORT} is used by another service; serving the app on "
            f"port {server.server_address[1]} instead."
        )
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(scope="session")
def base_url(app_server: str) -> str:
    return app_server


@pytest.fixture
def dashboard(page: Page, base_url: str) -> DataQualityApp:
    """App opened at index.html with the welcome modal and loading overlay cleared."""
    return DataQualityApp(page, base_url).open()


@pytest.fixture
def issues_grid(dashboard: DataQualityApp) -> DataQualityApp:
    """App navigated to the Data Issues grid, fully loaded."""
    return dashboard.go_to_data_issues()
