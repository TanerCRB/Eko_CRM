"""The Google implementation of the calendar-provider interface (EKO-5-01; ADR-0006 *OAuth flow
and scope*, *Token storage*, *Logging*; the EKO-5-01 ADR-0006 addendum draft, section 1).

The backend is a confidential OAuth 2.0 client of Google's web-server flow with PKCE (S256),
asking for offline access and for consent at every link, and for exactly one scope. Every Google
host, the scope string, Google's field names and its error reason codes live in this package and
nowhere else under `backend/app/`.

Nothing here logs a request or response body, a code, `state`, verifier, token or the message of a
Google error: only the HTTP status and Google's error reason code when it is one of the known
codes (ADR-0006 *Logging*). The access token a refresh returns is dropped at once; it is never
returned or stored (ADR-0006 *Token storage*). Every call is bounded by the client's timeout.

Since EKO-5-02 the event operations create, update, delete and read the event of a visit in the
grant's primary calendar (ADR-0006 *Event content*, *What is read back*): each first refreshes the
credential for a short-lived access token, used for that one call and dropped. Every insert, update
and delete is sent with `sendUpdates=none`, no attendee is ever set, the visibility is `private`,
and every request asks only for the read-back fields. A path carries the event identifier alone,
no customer value.

Since EKO-5-03 every create and update also writes the environment key, a second private property
holding this environment's identifier alone, and `list_events` lists the grant's live events
carrying it, page by page, asking only for the read-back and paging fields (the EKO-5-03 addendum
draft, sections 3 and 4). A listed or read event whose start or end is a `date` is returned as that
date's Warsaw midnight with `all_day` set; it raises no outcome.
"""

import logging
import re
import urllib.parse
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

import httpx

from app.core.settings import CalendarSettings
from app.domain.calendar_events import environment_of
from app.domain.warsaw import WARSAW
from app.integrations.calendar import (
    EventContent,
    EventExists,
    EventGone,
    EventRejected,
    EventVersion,
    Grant,
    GrantRefused,
    ProviderEvent,
    ProviderUnavailable,
    VersionRefused,
)

logger = logging.getLogger(__name__)

CALL_TIMEOUT_SECONDS = 5.0
# ADR-0006 *Scope*: exactly this one; never `openid`, `email` or `profile`.
SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
# Google's answer to a refused refresh or code, and to a revocation of a token already gone.
REFUSALS = frozenset({"invalid_grant", "invalid_token"})
_REASON = re.compile(r"[a-z_]{1,64}")
_RETRY_AFTER_LIMIT_SECONDS = 24 * 60 * 60
# ADR-0006 *What is read back*: the only fields any event request asks for.
READ_BACK_FIELDS = "id,status,start,end,updated,etag,extendedProperties/private"
# The private extended property that holds the application's marker.
MARKER_PROPERTY = "eko"
# EKO-5-03 (Q-A1 A): the private extended property holding this environment's identifier alone,
# the one polling's list filters on; Google matches a property's whole value only.
ENVIRONMENT_PROPERTY = "eko_env"
# What a list asks for: the read-back fields of each event, and the next page's token.
LIST_FIELDS = "items(id,status,start,end,updated,etag,extendedProperties/private),nextPageToken"
LIST_PAGE_SIZE = 250
# A list never follows more pages than this; a longer one fails rather than loop for ever.
LIST_PAGE_LIMIT = 200
TIME_ZONE = "Europe/Warsaw"
# Calendar API error reasons that are a rate limit, retried as such (ADR-0006 *Retry*).
# Every documented Calendar usage-limit reason, the daily project quota included (R-04).
RATE_LIMIT_REASONS = frozenset(
    {"rateLimitExceeded", "userRateLimitExceeded", "dailyLimitExceeded", "quotaExceeded"}
)
# The project has no Calendar API (EKO-5-07; C-2 A: the observed reason only): retried, not ended.
PROJECT_LEVEL_REASONS = frozenset({"accessNotConfigured"})
# The reason codes that may be logged as received; any other is logged as "unrecognised".
KNOWN_REASONS = RATE_LIMIT_REASONS | PROJECT_LEVEL_REASONS | frozenset(
    {
        "backendError", "conditionNotMet", "deleted", "duplicate", "forbidden",
        "forbiddenForNonOrganizer", "invalid", "notFound", "required", "authError",
        "insufficientPermissions", "timeRangeEmpty", "badRequest",
    }
)  # fmt: skip


@dataclass(frozen=True)
class Endpoints:
    authorization: str = "https://accounts.google.com/o/oauth2/v2/auth"
    exchange_endpoint: str = "https://oauth2.googleapis.com/token"
    revocation: str = "https://oauth2.googleapis.com/revoke"
    calendar: str = "https://www.googleapis.com/calendar/v3"


def http_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(CALL_TIMEOUT_SECONDS), follow_redirects=False)


def _reason(body: Any) -> str | None:
    code = body.get("error") if isinstance(body, dict) else None
    if not isinstance(code, str):
        return None
    return code if _REASON.fullmatch(code) else "unrecognised"


def _calendar_reason(answer: httpx.Response) -> str:
    """The Calendar API error's first reason code, if it is a known one; never its message."""
    try:
        body = answer.json() if answer.content else None
    except ValueError:
        return "none"
    error = body.get("error") if isinstance(body, dict) else None
    errors = error.get("errors") if isinstance(error, dict) else None
    first = errors[0] if isinstance(errors, list) and errors else None
    reason = first.get("reason") if isinstance(first, dict) else None
    if not isinstance(reason, str):
        return "none"
    return reason if reason in KNOWN_REASONS else "unrecognised"


def _wall(instant: datetime) -> dict[str, str]:
    return {"dateTime": instant.astimezone(WARSAW).isoformat(timespec="seconds"),
            "timeZone": TIME_ZONE}  # fmt: skip


def _instant(value: Any) -> datetime | None:
    """A read-back `start`/`end` (`dateTime`, or an all-day `date` as its Warsaw midnight) or an
    RFC 3339 `updated`, as an aware instant; None when absent or not readable."""
    if isinstance(value, dict):
        if isinstance(value.get("dateTime"), str):
            value = value["dateTime"]
        elif isinstance(value.get("date"), str):
            try:
                return datetime.combine(date.fromisoformat(value["date"]), time(), WARSAW)
            except ValueError:
                return None
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.utcoffset() is not None else None


def _retry_after(answer: httpx.Response) -> float | None:
    raw = answer.headers.get("retry-after", "").strip()
    if not raw.isdigit():
        return None
    return float(min(int(raw), _RETRY_AFTER_LIMIT_SECONDS))


class GoogleCalendarProvider:
    """The one calendar provider of the running application."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str | None,
        http: httpx.Client,
        endpoints: Endpoints | None = None,
    ) -> None:
        self._client_id = client_id
        self._secret = client_secret
        # None in the worker: it never exchanges a code, so it needs no callback address.
        self._redirect_uri = redirect_uri
        self._http = http
        self.endpoints = endpoints or Endpoints()

    @classmethod
    def from_settings(
        cls, settings: CalendarSettings, http: httpx.Client, redirect_uri: str | None
    ) -> "GoogleCalendarProvider":
        return cls(
            client_id=settings.app_google_oauth_client_id,
            client_secret=settings.app_google_oauth_client_secret.get_secret_value(),
            redirect_uri=redirect_uri,
            http=http,
        )

    @property
    def scopes(self) -> frozenset[str]:
        return frozenset({SCOPE})

    # Linking -----------------------------------------------------------------------------------

    def consent_url(self, state: str, challenge: str) -> str:
        if self._redirect_uri is None:
            raise RuntimeError("no redirect URI: this provider was built without one")
        query = urllib.parse.urlencode(
            {
                "response_type": "code",
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "scope": SCOPE,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"{self.endpoints.authorization}?{query}"

    def _post(self, url: str, form: dict[str, str], *, credentials: bool) -> dict[str, Any]:
        if credentials:
            form = {**form, "client_id": self._client_id, "client_secret": self._secret}
        try:
            answer = self._http.post(url, data=form)
        except httpx.HTTPError as exc:
            logger.warning("google unreachable: %s", type(exc).__name__)
            raise ProviderUnavailable from None
        body: Any = None
        if answer.content:
            try:
                body = answer.json()
            except ValueError:
                body = None
        if answer.status_code == 200:
            return body if isinstance(body, dict) else {}
        reason = _reason(body)
        if answer.status_code in (400, 401) and reason in REFUSALS:
            logger.info("google refused the grant: status %s, %s", answer.status_code, reason)
            raise GrantRefused
        logger.warning("google answered status %s, reason %s", answer.status_code, reason or "none")
        if answer.status_code in (403, 429):
            raise ProviderUnavailable(_retry_after(answer))
        raise ProviderUnavailable

    def exchange(self, code: str, verifier: str) -> Grant:
        if self._redirect_uri is None:
            raise RuntimeError("no redirect URI: this provider was built without one")
        body = self._post(
            self.endpoints.exchange_endpoint,
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": self._redirect_uri,
            },
            credentials=True,
        )
        access, refresh, scope = (body.get(k) for k in ("access_token", "refresh_token", "scope"))
        if not isinstance(access, str) or not access:
            logger.warning("google token answer holds no access token")
            raise ProviderUnavailable
        scopes = frozenset(scope.split()) if isinstance(scope, str) else frozenset()
        credential = refresh if isinstance(refresh, str) and refresh else None
        return Grant(credential=credential, scopes=scopes, revocable=credential or access)

    def refresh(self, credential: str) -> None:
        body = self._post(
            self.endpoints.exchange_endpoint,
            {"grant_type": "refresh_token", "refresh_token": credential},
            credentials=True,
        )
        if not isinstance(body.get("access_token"), str):
            logger.warning("google refresh answer holds no access token")
            raise ProviderUnavailable

    def revoke(self, credential: str) -> None:
        # In the body, never the query: a URL may reach a log line.
        self._post(self.endpoints.revocation, {"token": credential}, credentials=False)

    # Events: EKO-5-02 (and EKO-5-03) ------------------------------------------------------------

    def _access_token(self, credential: str) -> str:
        """A short-lived access token for one call; refused and failed refreshes keep their link
        mapping (`GrantRefused`, `ProviderUnavailable`)."""
        body = self._post(
            self.endpoints.exchange_endpoint,
            {"grant_type": "refresh_token", "refresh_token": credential},
            credentials=True,
        )
        token = body.get("access_token")
        if not isinstance(token, str) or not token:
            logger.warning("google refresh answer holds no access token")
            raise ProviderUnavailable
        return token

    def _event_url(self, event_id: str | None = None) -> str:
        base = f"{self.endpoints.calendar}/calendars/primary/events"
        return base if event_id is None else f"{base}/{urllib.parse.quote(event_id, safe='')}"

    def _call(
        self,
        method: str,
        credential: str,
        url: str,
        *,
        write: bool,
        body: dict[str, Any] | None = None,
        version: str | None = None,
        query: dict[str, str] | None = None,
    ) -> httpx.Response:
        """One Calendar API request: a success answer, or a neutral outcome raised."""
        token = self._access_token(credential)
        params = {"sendUpdates": "none"} if write else {}
        if method != "DELETE":
            params["fields"] = READ_BACK_FIELDS
        params.update(query or {})
        headers = {"Authorization": f"Bearer {token}"}
        if version is not None:
            headers["If-Match"] = version
        try:
            answer = self._http.request(method, url, params=params, json=body, headers=headers)
        except httpx.HTTPError as exc:
            logger.warning("google calendar unreachable: %s", type(exc).__name__)
            raise ProviderUnavailable from None
        if answer.status_code < 300:
            return answer
        reason = _calendar_reason(answer)
        logger.warning("google calendar answered status %s, reason %s", answer.status_code, reason)
        status = answer.status_code
        if status == 429 or (status == 403 and reason in RATE_LIMIT_REASONS):
            raise ProviderUnavailable(_retry_after(answer))
        if status == 403 and reason in PROJECT_LEVEL_REASONS:
            # G-1 A: no `Retry-After` is honoured here; the cadence alone applies.
            raise ProviderUnavailable
        if status == 409:
            raise EventExists
        if status == 412:
            raise VersionRefused
        if status in (404, 410):
            raise EventGone
        if status in (400, 403):
            raise EventRejected
        raise ProviderUnavailable

    def _fields(self, content: EventContent) -> dict[str, Any]:
        """Exactly the ADR-0006 *Event content* fields but the identifier; no attendee ever."""
        fields: dict[str, Any] = {"summary": content.title}
        if content.location is not None:
            fields["location"] = content.location
        fields.update(
            description=content.description,
            start=_wall(content.starts_at),
            end=_wall(content.ends_at),
            extendedProperties={"private": self._private(content.marker)},
            visibility="private",
        )
        return fields

    @staticmethod
    def _private(marker: str) -> dict[str, str]:
        """The marker and, since EKO-5-03, the environment key beside it."""
        private = {MARKER_PROPERTY: marker}
        environment = environment_of(marker)
        if environment:
            private[ENVIRONMENT_PROPERTY] = environment
        return private

    def _version(self, answer: httpx.Response, event_id: str) -> EventVersion:
        body = answer.json() if answer.content else None
        found = body if isinstance(body, dict) else {}
        etag, updated = found.get("etag"), _instant(found.get("updated"))
        if not isinstance(etag, str) or updated is None:
            logger.warning("google calendar answer holds no version")
            raise ProviderUnavailable
        return EventVersion(event_id=event_id, version=etag, updated_at=updated)

    def create_event(self, credential: str, event_id: str, content: EventContent) -> EventVersion:
        body = {"id": event_id, **self._fields(content)}
        answer = self._call("POST", credential, self._event_url(), write=True, body=body)
        return self._version(answer, event_id)

    def update_event(
        self, credential: str, event_id: str, content: EventContent, version: str
    ) -> EventVersion:
        # A patch that names every field, an absent location as null: a value cleared in the
        # application is cleared in Google, and a rep's own colour or reminder stays.
        body = {"location": None, **self._fields(content)}
        answer = self._call(
            "PATCH", credential, self._event_url(event_id), write=True, body=body, version=version
        )
        return self._version(answer, event_id)

    def delete_event(self, credential: str, event_id: str) -> None:
        self._call("DELETE", credential, self._event_url(event_id), write=True)

    def read_event(self, credential: str, event_id: str) -> ProviderEvent | None:
        try:
            answer = self._call("GET", credential, self._event_url(event_id), write=False)
        except EventGone:
            return None
        body = answer.json() if answer.content else None
        return _event(body if isinstance(body, dict) else {}, event_id)

    def list_events(
        self, credential: str, marker: str, *, ends_after: datetime
    ) -> list[ProviderEvent]:
        if ends_after.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        query = {
            "privateExtendedProperty": f"{ENVIRONMENT_PROPERTY}={marker}",
            # Google's lower bound on an event's end, exclusive; RFC 3339 with an explicit offset.
            "timeMin": ends_after.astimezone(UTC).isoformat(),
            "fields": LIST_FIELDS,
            "maxResults": str(LIST_PAGE_SIZE),
        }
        found: list[ProviderEvent] = []
        for _ in range(LIST_PAGE_LIMIT):
            try:
                answer = self._call("GET", credential, self._event_url(), write=False, query=query)
            except (EventGone, EventExists, VersionRefused, EventRejected):
                # A list answered "not found" or refused says nothing about any event.
                raise ProviderUnavailable from None
            body = answer.json() if answer.content else None
            page = body if isinstance(body, dict) else {}
            items = page.get("items")
            for item in items if isinstance(items, list) else []:
                identifier = item.get("id") if isinstance(item, dict) else None
                if not isinstance(identifier, str):
                    logger.warning("google calendar list holds an event without an identifier")
                    raise ProviderUnavailable
                event = _event(item, identifier)
                if not event.cancelled:
                    found.append(event)
            token = page.get("nextPageToken")
            if not isinstance(token, str) or not token:
                return found
            query = {**query, "pageToken": token}
        logger.warning("google calendar list holds more pages than the limit")
        raise ProviderUnavailable


def _is_date(value: Any) -> bool:
    """An all-day `start` or `end`: a `date` without a `dateTime`."""
    if not isinstance(value, dict) or "dateTime" in value:
        return False
    return isinstance(value.get("date"), str)


def _event(found: dict[str, Any], event_id: str) -> ProviderEvent:
    """A read-back event, from a direct read or a list's item; `ProviderUnavailable` when it holds
    no version or, live, no readable start or end."""
    etag, updated = found.get("etag"), _instant(found.get("updated"))
    if not isinstance(etag, str) or updated is None:
        logger.warning("google calendar answer holds no version")
        raise ProviderUnavailable
    private = (found.get("extendedProperties") or {}).get("private") or {}
    marker = private.get(MARKER_PROPERTY) if isinstance(private, dict) else None
    starts, ends = _instant(found.get("start")), _instant(found.get("end"))
    cancelled = found.get("status") == "cancelled"
    if starts is None or ends is None:
        if not cancelled:
            logger.warning("google calendar event holds no readable start or end")
            raise ProviderUnavailable
        starts = ends = updated
    return ProviderEvent(
        event_id=event_id,
        version=etag,
        starts_at=starts,
        ends_at=ends,
        cancelled=cancelled,
        updated_at=updated,
        marker=marker if isinstance(marker, str) else None,
        all_day=_is_date(found.get("start")) or _is_date(found.get("end")),
    )
