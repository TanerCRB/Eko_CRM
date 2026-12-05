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
The event operations are declared by the interface and filled in by EKO-5-02 and EKO-5-03; here
they send nothing.
"""

import logging
import re
import urllib.parse
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.settings import CalendarSettings
from app.integrations.calendar import (
    EventContent,
    EventVersion,
    Grant,
    GrantRefused,
    ProviderEvent,
    ProviderUnavailable,
)

logger = logging.getLogger(__name__)

CALL_TIMEOUT_SECONDS = 5.0
# ADR-0006 *Scope*: exactly this one; never `openid`, `email` or `profile`.
SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
# Google's answer to a refused refresh or code, and to a revocation of a token already gone.
REFUSALS = frozenset({"invalid_grant", "invalid_token"})
_REASON = re.compile(r"[a-z_]{1,64}")
_RETRY_AFTER_LIMIT_SECONDS = 24 * 60 * 60


@dataclass(frozen=True)
class Endpoints:
    authorization: str = "https://accounts.google.com/o/oauth2/v2/auth"
    token: str = "https://oauth2.googleapis.com/token"  # noqa: S105 - an endpoint, not a secret
    revocation: str = "https://oauth2.googleapis.com/revoke"


def http_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(CALL_TIMEOUT_SECONDS), follow_redirects=False)


def _reason(body: Any) -> str | None:
    code = body.get("error") if isinstance(body, dict) else None
    if not isinstance(code, str):
        return None
    return code if _REASON.fullmatch(code) else "unrecognised"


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
            self.endpoints.token,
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
            self.endpoints.token,
            {"grant_type": "refresh_token", "refresh_token": credential},
            credentials=True,
        )
        if not isinstance(body.get("access_token"), str):
            logger.warning("google refresh answer holds no access token")
            raise ProviderUnavailable

    def revoke(self, credential: str) -> None:
        # In the body, never the query: a URL may reach a log line.
        self._post(self.endpoints.revocation, {"token": credential}, credentials=False)

    # Events: EKO-5-02 and EKO-5-03 --------------------------------------------------------------

    def create_event(self, credential: str, event_id: str, content: EventContent) -> EventVersion:
        raise NotImplementedError("event operations arrive with EKO-5-02")

    def update_event(
        self, credential: str, event_id: str, content: EventContent, version: str
    ) -> EventVersion:
        raise NotImplementedError("event operations arrive with EKO-5-02")

    def delete_event(self, credential: str, event_id: str) -> None:
        raise NotImplementedError("event operations arrive with EKO-5-02")

    def read_event(self, credential: str, event_id: str) -> ProviderEvent | None:
        raise NotImplementedError("event operations arrive with EKO-5-03")

    def list_events(self, credential: str, marker: str) -> list[ProviderEvent]:
        raise NotImplementedError("event operations arrive with EKO-5-03")
