"""A local stand-in for Google's OAuth 2.0 endpoints in the EKO-5-01 carriers (ADR-0006 *OAuth
flow and scope*, *Token storage*; the criteria's "Google test double").

It serves the token endpoint (authorization-code exchange and refresh) and the revocation
endpoint. A code is issued by the test for an S256 challenge it read from the authorization URL
the backend built; the exchange is refused unless `code_verifier` matches that challenge, the
client credentials and the redirect URI are the configured ones, and the code is used once. The
token answer reports the scope the test chose, and can carry bait values (an access token, an ID
token, an e-mail address, a `sub`, a name) that must never be stored. A refresh and a revocation
answer per mode: accepted, refused as an invalid grant, a server error, a rate limit, or a
dropped connection. Every request is recorded with its path and form, so a test sees what the
backend sent; any other path is recorded and answered 404. Its fidelity to Google is unproven
(K-01 *Foundation*). Every value is synthetic (ADR-0005).
"""

import base64
import hashlib
import json
import secrets
import threading
import urllib.parse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

CLIENT_ID = "synthetic-calendar-client-501.apps.invalid"
CLIENT_SECRET = "synthetic-calendar-client-secret-501"
SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
TOKEN_PATH = "/token"
REVOKE_PATH = "/revoke"
AUTHORIZE_PATH = "/o/oauth2/v2/auth"

ACCEPT = "accept"
INVALID_GRANT = "invalid_grant"
SERVER_ERROR = "server_error"
RATE_LIMIT = "rate_limit"
DROP = "drop"
MODES = (ACCEPT, INVALID_GRANT, SERVER_ERROR, RATE_LIMIT, DROP)


def s256(verifier: str) -> str:
    raw = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@dataclass
class Issued:
    challenge: str
    scope: str | None
    refresh_token: str | None
    access_token: str
    extra: dict[str, Any]
    used: bool = False


@dataclass
class Received:
    path: str
    form: dict[str, str]
    query: str


@dataclass
class Double:
    base_url: str = ""
    redirect_uri: str = ""
    codes: dict[str, Issued] = field(default_factory=dict)
    received: list[Received] = field(default_factory=list)
    refresh_mode: str = ACCEPT
    revoke_mode: str = ACCEPT
    # Seconds a rate-limit answer asks the caller to wait.
    retry_after: int = 0
    # The message Google's error answers carry; a test plants a marker in it (ADR-0006-C14).
    error_description: str = "synthetic error description"
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def authorization_endpoint(self) -> str:
        return f"{self.base_url}{AUTHORIZE_PATH}"

    @property
    def token_endpoint(self) -> str:
        return f"{self.base_url}{TOKEN_PATH}"

    @property
    def revocation_endpoint(self) -> str:
        return f"{self.base_url}{REVOKE_PATH}"

    def issue(
        self,
        challenge: str,
        *,
        scope: str | None = SCOPE,
        code: str | None = None,
        refresh_token: str | None = None,
        access_token: str | None = None,
        extra: dict[str, Any] | None = None,
        with_refresh_token: bool = True,
    ) -> str:
        """A code Google would hand the browser after consent for this challenge."""
        issued = code or f"code-{secrets.token_urlsafe(12)}"
        with self.lock:
            self.codes[issued] = Issued(
                challenge=challenge,
                scope=scope,
                refresh_token=(refresh_token or f"refresh-{secrets.token_urlsafe(16)}")
                if with_refresh_token
                else None,
                access_token=access_token or f"access-{secrets.token_urlsafe(16)}",
                extra=dict(extra or {}),
            )
        return issued

    def requests(self, path: str | None = None) -> list[Received]:
        with self.lock:
            return [r for r in self.received if path is None or r.path == path]

    def exchanges(self) -> list[Received]:
        return [
            r for r in self.requests(TOKEN_PATH) if r.form.get("grant_type") == "authorization_code"
        ]

    def refreshes(self) -> list[Received]:
        return [r for r in self.requests(TOKEN_PATH) if r.form.get("grant_type") == "refresh_token"]

    def revocations(self) -> list[Received]:
        return self.requests(REVOKE_PATH)

    def revoked_tokens(self) -> list[str]:
        return [r.form.get("token", "") for r in self.revocations()]

    def forget(self) -> None:
        with self.lock:
            self.received.clear()


def _error(handler: BaseHTTPRequestHandler, status: int, code: str, double: Double) -> None:
    body = {"error": code, "error_description": double.error_description}
    _json(handler, status, body)


def _json(
    handler: BaseHTTPRequestHandler,
    status: int,
    body: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> None:
    raw = json.dumps(body).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(raw)))
    for name, value in (headers or {}).items():
        handler.send_header(name, value)
    handler.end_headers()
    handler.wfile.write(raw)


def _answer_mode(handler: BaseHTTPRequestHandler, mode: str, double: Double) -> bool:
    """Answers a failure mode; False when the mode is `accept` and the caller answers itself."""
    if mode == DROP:
        handler.close_connection = True
        handler.connection.close()
        return True
    if mode == SERVER_ERROR:
        _error(handler, 500, "internal_failure", double)
        return True
    if mode == RATE_LIMIT:
        _json(
            handler,
            429,
            {"error": "rate_limit_exceeded", "error_description": double.error_description},
            {"Retry-After": str(double.retry_after)},
        )
        return True
    if mode == INVALID_GRANT:
        _error(handler, 400, "invalid_grant", double)
        return True
    return False


def _handler(double: Double) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
            return

        def _form(self) -> dict[str, str]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            return {k: v for k, v in urllib.parse.parse_qsl(raw, keep_blank_values=True)}

        def do_GET(self) -> None:
            parts = urllib.parse.urlsplit(self.path)
            with double.lock:
                double.received.append(Received(parts.path, {}, parts.query))
            _json(self, 404, {"error": "not_found"})

        def do_POST(self) -> None:
            parts = urllib.parse.urlsplit(self.path)
            form = self._form()
            with double.lock:
                double.received.append(Received(parts.path, form, parts.query))
            if parts.path == TOKEN_PATH:
                self._token(form)
            elif parts.path == REVOKE_PATH:
                if not _answer_mode(self, double.revoke_mode, double):
                    _json(self, 200, {})
            else:
                _json(self, 404, {"error": "not_found"})

        def _token(self, form: dict[str, str]) -> None:
            if form.get("client_id") != CLIENT_ID or form.get("client_secret") != CLIENT_SECRET:
                _error(self, 401, "invalid_client", double)
                return
            grant = form.get("grant_type")
            if grant == "refresh_token":
                if not _answer_mode(self, double.refresh_mode, double):
                    _json(
                        self,
                        200,
                        {
                            "access_token": f"access-{secrets.token_urlsafe(16)}",
                            "expires_in": 3599,
                            "token_type": "Bearer",
                            "scope": SCOPE,
                        },
                    )
                return
            if grant != "authorization_code":
                _error(self, 400, "unsupported_grant_type", double)
                return
            with double.lock:
                issued = double.codes.get(form.get("code", ""))
                usable = issued is not None and not issued.used
                if issued is not None:
                    issued.used = True
            verifier = form.get("code_verifier", "")
            if (
                issued is None
                or not usable
                or not verifier
                or s256(verifier) != issued.challenge
                or form.get("redirect_uri") != double.redirect_uri
            ):
                _error(self, 400, "invalid_grant", double)
                return
            body: dict[str, Any] = {
                "access_token": issued.access_token,
                "expires_in": 3599,
                "token_type": "Bearer",
                **issued.extra,
            }
            if issued.refresh_token is not None:
                body["refresh_token"] = issued.refresh_token
            if issued.scope is not None:
                body["scope"] = issued.scope
            _json(self, 200, body)

    return Handler


class _Server(ThreadingHTTPServer):
    allow_reuse_address = True


class DoubleServer:
    """The double on a free local port, served from daemon threads."""

    def __init__(self, double: Double | None = None) -> None:
        self.double = double or Double()
        self.server = _Server(("127.0.0.1", 0), _handler(self.double))
        self.server.daemon_threads = True
        self.double.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> Double:
        self.thread.start()
        return self.double

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()
