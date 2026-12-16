"""A local stand-in for Google's OAuth 2.0 endpoints in the EKO-5-01 carriers (ADR-0006 *OAuth
flow and scope*, *Token storage*; the criteria's "Google test double"), and, since EKO-5-02, for
the Calendar API's event endpoints of each grant's primary calendar (see `Calendar` below), and,
since EKO-5-03, for its list of events: the private-extended-property filter, the field selection
and paging, with a "leaky" mode in which the filter is not applied.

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
import re
import secrets
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as wall_time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from zoneinfo import ZoneInfo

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
    # EKO-5-02: the access token each refresh issued, and the refresh token (the grant) it is for.
    access_tokens: dict[str, str] = field(default_factory=dict)
    # Refresh and revocation requests for these tokens are held this long before they are answered.
    hold_tokens: set[str] = field(default_factory=set)
    hold_seconds: float = 8.0
    calendar: "Calendar" = field(default_factory=lambda: Calendar())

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
        account: str | None = None,
    ) -> str:
        """A code Google would hand the browser after consent for this challenge. EKO-5-05 (C-11
        A on #379): the grant reaches the calendar of `account` when the test names one; by
        default it is a new account of its own, so a new grant still reaches a new empty
        calendar, as every test before EKO-5-05 relied on."""
        issued = code or f"code-{secrets.token_urlsafe(12)}"
        refresh = (
            (refresh_token or f"refresh-{secrets.token_urlsafe(16)}")
            if with_refresh_token
            else None
        )
        with self.lock:
            self.codes[issued] = Issued(
                challenge=challenge,
                scope=scope,
                refresh_token=refresh,
                access_token=access_token or f"access-{secrets.token_urlsafe(16)}",
                extra=dict(extra or {}),
            )
        if account is not None and refresh is not None:
            self.calendar.reach(refresh, account)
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
        self.calendar.forget()

    @property
    def calendar_endpoint(self) -> str:
        return f"{self.base_url}{CALENDAR_BASE}"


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
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _form(self) -> dict[str, str]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            return {k: v for k, v in urllib.parse.parse_qsl(raw, keep_blank_values=True)}

        def do_GET(self) -> None:
            parts = urllib.parse.urlsplit(self.path)
            if parts.path.startswith(CALENDAR_BASE):
                _calendar(self, double, "GET")
                return
            with double.lock:
                double.received.append(Received(parts.path, {}, parts.query))
            _json(self, 404, {"error": "not_found"})

        def do_PATCH(self) -> None:
            _calendar(self, double, "PATCH")

        def do_PUT(self) -> None:
            _calendar(self, double, "PUT")

        def do_DELETE(self) -> None:
            _calendar(self, double, "DELETE")

        def do_POST(self) -> None:
            parts = urllib.parse.urlsplit(self.path)
            if parts.path.startswith(CALENDAR_BASE):
                _calendar(self, double, "POST")
                return
            form = self._form()
            with double.lock:
                double.received.append(Received(parts.path, form, parts.query))
            if parts.path == TOKEN_PATH:
                self._token(form)
            elif parts.path == REVOKE_PATH:
                if form.get("token") in double.hold_tokens:
                    time.sleep(double.hold_seconds)
                if not _answer_mode(self, double.revoke_mode, double):
                    _json(self, 200, {})
            else:
                _json(self, 404, {"error": "not_found"})

        def _token(self, form: dict[str, str]) -> None:
            if form.get("client_id") != CLIENT_ID or form.get("client_secret") != CLIENT_SECRET:
                _error(self, 401, "invalid_client", double)
                return
            grant = form.get("grant_type")
            if grant == "refresh_token" and form.get("refresh_token") in double.hold_tokens:
                time.sleep(double.hold_seconds)
            if grant == "refresh_token":
                if not _answer_mode(self, double.refresh_mode, double):
                    access = f"access-{secrets.token_urlsafe(16)}"
                    with double.lock:
                        double.access_tokens[access] = form.get("refresh_token", "")
                    _json(
                        self,
                        200,
                        {
                            "access_token": access,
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


# The Calendar API (EKO-5-02) ---------------------------------------------------------------------

CALENDAR_BASE = "/calendar/v3"
EVENTS_PATH = f"{CALENDAR_BASE}/calendars/primary/events"
# Google's rule for a caller-chosen event identifier: base32hex, 5 to 1024 characters.
EVENT_ID = re.compile(r"[a-v0-9]{5,1024}")
# What the double answers of an event, whatever `fields` asked: the ADR-0006 read-back set.
READ_BACK = ("id", "status", "start", "end", "updated", "etag", "extendedProperties")

# Calendar answers besides ACCEPT, SERVER_ERROR, RATE_LIMIT and DROP.
# Held until released (then carried out) or until `hang_seconds` pass (then dropped, nothing done).
HANG = "hang"
STORE_AND_DROP = "store_and_drop"  # carried out, then the connection dropped: a lost answer
BAD_REQUEST = "bad_request"  # 400, reason `invalid`
FORBIDDEN = "forbidden"  # 403, reason `forbidden`: not a rate limit
RATE_LIMIT_403 = "rate_limit_403"  # 403, reason `rateLimitExceeded`
# EKO-5-02 fix round 1 (R-04): the other documented Calendar usage-limit reasons, each a 403.
DAILY_LIMIT_403 = "daily_limit_403"  # reason `dailyLimitExceeded`
USER_RATE_LIMIT_403 = "user_rate_limit_403"  # reason `userRateLimitExceeded`
QUOTA_403 = "quota_403"  # reason `quotaExceeded`
# R-03: answers no operation of the double gives on its own, for any operation.
NOT_FOUND = "not_found"  # 404, reason `notFound`
CONFLICT = "conflict"  # 409, reason `duplicate`
GONE = "gone"  # 410, reason `deleted` (EKO-5-03: a direct read Google answers "deleted")
CHANGED_BEFORE_WRITE = "changed_before_write"  # someone writes the event first: 412 on If-Match
OPERATIONS = ("insert", "get", "patch", "delete", "list")
# EKO-5-07: a Google Cloud project without the Calendar API (observed 2026-12-09, F-1), and the
# test-only refusals its contrasts need; the case twin, the unknown and the empty reason are not
# Google answers anyone has observed.
ACCESS_NOT_CONFIGURED = "access_not_configured"  # 403, reason `accessNotConfigured`
ACCESS_NOT_CONFIGURED_CASE = "access_not_configured_case"  # 403, reason `AccessNotConfigured`
ACCESS_NOT_CONFIGURED_400 = "access_not_configured_400"  # 400, reason `accessNotConfigured`
FORBIDDEN_FOR_NON_ORGANIZER = "forbidden_for_non_organizer"  # 403 `forbiddenForNonOrganizer`
INSUFFICIENT_PERMISSIONS = "insufficient_permissions"  # 403 `insufficientPermissions`
UNKNOWN_REASON = "someOtherReason"
UNKNOWN_REASON_403 = "unknown_reason_403"  # 403, reason `someOtherReason`
NO_REASON_403 = "no_reason_403"  # 403 with an empty `errors` list
# Mode -> (status, reason); a reason of None answers an empty `errors` list.
EKO507_REFUSALS: dict[str, tuple[int, str | None]] = {
    ACCESS_NOT_CONFIGURED: (403, "accessNotConfigured"),
    ACCESS_NOT_CONFIGURED_CASE: (403, "AccessNotConfigured"),
    ACCESS_NOT_CONFIGURED_400: (400, "accessNotConfigured"),
    FORBIDDEN_FOR_NON_ORGANIZER: (403, "forbiddenForNonOrganizer"),
    INSUFFICIENT_PERMISSIONS: (403, "insufficientPermissions"),
    UNKNOWN_REASON_403: (403, UNKNOWN_REASON),
    NO_REASON_403: (403, None),
}


@dataclass
class StoredEvent:
    body: dict[str, Any]
    etag: str
    updated: datetime
    status: str = "confirmed"

    @property
    def live(self) -> bool:
        return self.status != "cancelled"


@dataclass
class CalendarRequest:
    """One request to the Calendar API, as it crossed the wire."""

    method: str
    operation: str
    path: str
    query: str
    params: dict[str, list[str]]
    headers: dict[str, str]
    raw: str
    body: Any
    # The grant (refresh token) of the access token the request carried; None when unknown.
    grant: str | None

    def wire(self) -> str:
        """Every part of the request a value could hide in, as one text."""
        headers = "\n".join(f"{k}: {v}" for k, v in sorted(self.headers.items()))
        return f"{self.method} {self.path}?{self.query}\n{headers}\n{self.raw}"


@dataclass
class Calendar:
    """One primary calendar per Google account; every request kept. EKO-5-05 (C-11 A on #379):
    each grant (refresh token) reaches its account's calendar. A grant the test mapped to no
    account is an account of its own, named by its refresh token, so every helper taking a grant
    reaches the calendar it reached before EKO-5-05, and a later grant mapped to that name reaches
    the same calendar, as a relink of the same Google account does (A-25). Revocation and the
    refresh stay per grant."""

    # Keyed by account.
    events: dict[str, dict[str, StoredEvent]] = field(default_factory=dict)
    # Grant -> account, for the grants a test mapped.
    accounts: dict[str, str] = field(default_factory=dict)
    requests: list[CalendarRequest] = field(default_factory=list)
    modes: dict[str, str] = field(default_factory=lambda: dict.fromkeys(OPERATIONS, ACCEPT))
    # Answers used once each, in order, before `modes` (operation -> modes).
    script: dict[str, list[str]] = field(default_factory=dict)
    retry_after: str | None = None
    hang_seconds: float = 8.0
    release: threading.Event = field(default_factory=threading.Event)
    # Set while a request is held, so a test knows it arrived.
    holding: threading.Event = field(default_factory=threading.Event)
    # Event identifiers whose updates and deletions, and grants whose every request, are held as
    # `HANG` holds them.
    hold_ids: set[str] = field(default_factory=set)
    hold_grants: set[str] = field(default_factory=set)
    # Every request of these grants is answered only after this many seconds (R-02).
    slow_grants: set[str] = field(default_factory=set)
    slow_seconds: float = 1.5
    lock: threading.Lock = field(default_factory=threading.Lock)
    _tick: int = 0
    # EKO-5-03: the most events one list answer holds; a later page is named by `nextPageToken`.
    page_size: int = 250
    # EKO-5-03: a list that ignores its `privateExtendedProperty` filter, so a test sees what the
    # application does with events a filtering Google would never have returned (K-01).
    leaky: bool = False
    # EKO-5-03: `updated` instants used once each, in order, before the strictly increasing ones,
    # so a test sets when a write lands against the backend's clock (K-03).
    stamps: list[datetime] = field(default_factory=list)

    def forget(self) -> None:
        with self.lock:
            self.requests.clear()

    def now(self) -> datetime:
        """A strictly increasing `updated` instant, or the next one a test queued in `stamps`."""
        with self.lock:
            if self.stamps:
                return self.stamps.pop(0)
            self._tick += 1
            tick = self._tick
        return datetime(2026, 11, 1, tzinfo=UTC) + timedelta(milliseconds=tick)

    def mode(self, operation: str) -> str:
        with self.lock:
            queued = self.script.get(operation)
            if queued:
                return queued.pop(0)
            return self.modes[operation]

    def reach(self, grant: str, account: str) -> None:
        """The grant reaches `account`'s calendar from now on."""
        with self.lock:
            self.accounts[grant] = account

    def account_of(self, grant: str) -> str:
        with self.lock:
            return self.accounts.get(grant, grant)

    def of(self, grant: str) -> dict[str, StoredEvent]:
        """The calendar the grant reaches."""
        with self.lock:
            return self.events.setdefault(self.accounts.get(grant, grant), {})

    def live(self, grant: str) -> dict[str, StoredEvent]:
        return {k: v for k, v in self.of(grant).items() if v.live}

    def writes(self) -> list[CalendarRequest]:
        return [r for r in self.all() if r.method != "GET"]

    def all(self, operation: str | None = None) -> list[CalendarRequest]:
        with self.lock:
            return [r for r in self.requests if operation is None or r.operation == operation]

    def snapshot(self, grant: str) -> str:
        """The grant's calendar as text, for a byte-equal comparison."""
        found = self.of(grant)
        return json.dumps(
            {
                k: [v.body, v.etag, v.updated.isoformat(), v.status]
                for k, v in sorted(found.items())
            },
            sort_keys=True,
        )

    # Changes made in Google, by hand or by another client --------------------------------------

    def plant(self, grant: str, event_id: str, body: dict[str, Any]) -> StoredEvent:
        stored = StoredEvent({**body, "id": event_id}, _etag(), self.now())
        self.of(grant)[event_id] = stored
        return stored

    def edit(
        self, grant: str, event_id: str, *, at: datetime | None = None, **changes: Any
    ) -> None:
        """A change made in Google; `at` is its `updated` instant when the test names one."""
        stored = self.of(grant)[event_id]
        stored.body.update(changes)
        stored.etag, stored.updated = _etag(), at or self.now()

    def cancel(self, grant: str, event_id: str) -> None:
        stored = self.of(grant)[event_id]
        stored.status, stored.etag, stored.updated = "cancelled", _etag(), self.now()

    def lists(self) -> list[CalendarRequest]:
        """Every list request, every page counted (EKO-5-03)."""
        return self.all("list")

    def direct_reads(self, event_id: str | None = None) -> list[CalendarRequest]:
        """Every read of one event by its identifier (EKO-5-03)."""
        return [r for r in self.all("get") if event_id is None or r.path.endswith(f"/{event_id}")]

    def remove(self, grant: str, event_id: str) -> None:
        self.of(grant).pop(event_id, None)


def _etag() -> str:
    return f'"{secrets.token_hex(8)}"'


def _instant(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _event_answer(event_id: str, stored: StoredEvent) -> dict[str, Any]:
    full = {**stored.body, "id": event_id, "etag": stored.etag, "status": stored.status,
            "updated": _instant(stored.updated)}  # fmt: skip
    return {k: full[k] for k in READ_BACK if k in full}


def _calendar_error(
    handler: BaseHTTPRequestHandler, status: int, reason: str | None, double: Double
) -> None:
    message = f"{reason}: {double.error_description}"
    errors = [] if reason is None else [{"domain": "global", "reason": reason, "message": message}]
    _json(
        handler,
        status,
        {
            "error": {
                "code": status,
                "message": message,
                "errors": errors,
            }
        },
        {"Retry-After": double.calendar.retry_after} if double.calendar.retry_after else None,
    )


def _calendar(handler: BaseHTTPRequestHandler, double: Double, method: str) -> None:
    calendar = double.calendar
    parts = urllib.parse.urlsplit(handler.path)
    length = int(handler.headers.get("Content-Length") or 0)
    raw = handler.rfile.read(length).decode("utf-8") if length else ""
    try:
        body = json.loads(raw) if raw else None
    except ValueError:
        body = None
    token = (handler.headers.get("Authorization") or "").removeprefix("Bearer ")
    with double.lock:
        grant = double.access_tokens.get(token)
    rest = parts.path.removeprefix(EVENTS_PATH)
    event_id = urllib.parse.unquote(rest.removeprefix("/")) if rest.startswith("/") else None
    operation = {
        ("POST", None): "insert",
        ("GET", None): "list",
        ("GET", "id"): "get",
        ("PATCH", "id"): "patch",
        ("PUT", "id"): "patch",
        ("DELETE", "id"): "delete",
    }.get((method, None if event_id is None else "id"), "other")
    if not parts.path.startswith(EVENTS_PATH):
        operation = "other"
    request = CalendarRequest(
        method=method,
        operation=operation,
        path=parts.path,
        query=parts.query,
        params=urllib.parse.parse_qs(parts.query, keep_blank_values=True),
        headers={k: v for k, v in handler.headers.items()},
        raw=raw,
        body=body,
        grant=grant,
    )
    with calendar.lock:
        calendar.requests.append(request)
    if operation == "other":
        _calendar_error(handler, 404, "notFound", double)
        return
    if grant is None:
        _calendar_error(handler, 401, "authError", double)
        return
    mode = calendar.mode(operation)
    if event_id in calendar.hold_ids and operation in ("patch", "delete"):
        mode = HANG
    if grant in calendar.slow_grants:
        time.sleep(calendar.slow_seconds)
    if grant in calendar.hold_grants:
        mode = HANG
    if mode == HANG:
        calendar.holding.set()
        mode = ACCEPT if calendar.release.wait(calendar.hang_seconds) else DROP
    if mode in EKO507_REFUSALS:
        status, refused = EKO507_REFUSALS[mode]
        _calendar_error(handler, status, refused, double)
        return
    if mode in (
        DROP, SERVER_ERROR, RATE_LIMIT, BAD_REQUEST, FORBIDDEN, RATE_LIMIT_403,
        DAILY_LIMIT_403, USER_RATE_LIMIT_403, QUOTA_403, NOT_FOUND, CONFLICT, GONE,
    ):  # fmt: skip
        if mode == DROP:
            handler.close_connection = True
            handler.connection.close()
            return
        status, reason = {
            SERVER_ERROR: (500, "backendError"),
            RATE_LIMIT: (429, "rateLimitExceeded"),
            BAD_REQUEST: (400, "invalid"),
            FORBIDDEN: (403, "forbidden"),
            RATE_LIMIT_403: (403, "rateLimitExceeded"),
            DAILY_LIMIT_403: (403, "dailyLimitExceeded"),
            USER_RATE_LIMIT_403: (403, "userRateLimitExceeded"),
            QUOTA_403: (403, "quotaExceeded"),
            NOT_FOUND: (404, "notFound"),
            CONFLICT: (409, "duplicate"),
            GONE: (410, "deleted"),
        }[mode]
        _calendar_error(handler, status, reason, double)
        return
    status, answer = _carry_out(calendar, grant, operation, event_id, body, request, mode)
    if mode == STORE_AND_DROP:
        handler.close_connection = True
        handler.connection.close()
        return
    if status == 204:
        handler.send_response(204)
        handler.send_header("Content-Length", "0")
        handler.end_headers()
    elif status >= 400:
        _calendar_error(handler, status, str(answer), double)
    else:
        _json(handler, status, answer)


def _carry_out(
    calendar: Calendar,
    grant: str,
    operation: str,
    event_id: str | None,
    body: Any,
    request: CalendarRequest,
    mode: str,
) -> tuple[int, Any]:
    events = calendar.of(grant)
    if operation == "list":
        return 200, _list_answer(calendar, events, request.params)
    if operation == "insert":
        chosen = body.get("id") if isinstance(body, dict) else None
        if not isinstance(chosen, str) or not EVENT_ID.fullmatch(chosen):
            return 400, "invalid"
        if chosen in events:
            return 409, "duplicate"
        stored = calendar.plant(grant, chosen, {k: v for k, v in body.items() if k != "id"})
        return 200, _event_answer(chosen, stored)
    assert event_id is not None
    stored_event = events.get(event_id)
    if operation == "get":
        if stored_event is None:
            return 404, "notFound"
        return 200, _event_answer(event_id, stored_event)
    if operation == "delete":
        if stored_event is None:
            return 404, "notFound"
        if not stored_event.live:
            return 410, "deleted"
        calendar.cancel(grant, event_id)
        return 204, None
    if stored_event is None or not stored_event.live:
        return 404, "notFound"
    if mode == CHANGED_BEFORE_WRITE:
        calendar.edit(grant, event_id)
    expected = request.headers.get("If-Match")
    if expected is not None and expected != stored_event.etag:
        return 412, "conditionNotMet"
    if not isinstance(body, dict):
        return 400, "invalid"
    if request.method == "PUT":
        stored_event.body = {k: v for k, v in body.items() if v is not None}
    else:
        for key, value in body.items():
            if value is None:
                stored_event.body.pop(key, None)
            else:
                stored_event.body[key] = value
    stored_event.etag, stored_event.updated = _etag(), calendar.now()
    return 200, _event_answer(event_id, stored_event)


def _matches(stored: StoredEvent, filters: list[str]) -> bool:
    """Google's `privateExtendedProperty=key=value`: every filter names one private property whose
    whole value equals the one given."""
    private = (stored.body.get("extendedProperties") or {}).get("private") or {}
    for wanted in filters:
        key, separator, value = wanted.partition("=")
        if not separator or private.get(key) != value:
            return False
    return True


# An all-day event's end date is read at midnight in the application's zone (EKO-5-03, R-03).
_DAY_ZONE = ZoneInfo("Europe/Warsaw")


def _end_of(stored: StoredEvent) -> datetime | None:
    """The stored event's end as an instant: a `dateTime` with its offset, or a `date` at
    Warsaw midnight; None when it holds neither."""
    end = stored.body.get("end")
    if not isinstance(end, dict):
        return None
    if isinstance(end.get("dateTime"), str):
        return datetime.fromisoformat(end["dateTime"])
    if isinstance(end.get("date"), str):
        return datetime.combine(date.fromisoformat(end["date"]), wall_time(), _DAY_ZONE)
    return None


def _ends_after(stored: StoredEvent, params: dict[str, list[str]]) -> bool:
    """Google's `timeMin`: an event ending after the bound, exclusive; no bound lists every one."""
    bound = params.get("timeMin")
    if not bound:
        return True
    end = _end_of(stored)
    return end is None or end > datetime.fromisoformat(bound[-1])


def _list_answer(
    calendar: Calendar, events: dict[str, StoredEvent], params: dict[str, list[str]]
) -> dict[str, Any]:
    """One page of the grant's live events (the cancelled ones too with `showDeleted=true`), in
    identifier order, filtered on the private properties and on `timeMin` unless the calendar is
    leaky."""
    shown_deleted = params.get("showDeleted", ["false"])[-1] == "true"
    filters = params.get("privateExtendedProperty", [])
    found = [
        (event_id, stored)
        for event_id, stored in sorted(events.items())
        if (stored.live or shown_deleted)
        and (calendar.leaky or (_matches(stored, filters) and _ends_after(stored, params)))
    ]
    size = calendar.page_size
    raw_size = params.get("maxResults", [""])[-1]
    if raw_size.isdigit() and int(raw_size) > 0:
        size = min(size, int(raw_size))
    token = params.get("pageToken", ["0"])[-1]
    start = int(token) if token.isdigit() else 0
    page = found[start : start + size]
    answer: dict[str, Any] = {"items": [_event_answer(k, v) for k, v in page]}
    if start + size < len(found):
        answer["nextPageToken"] = str(start + size)
    return answer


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
