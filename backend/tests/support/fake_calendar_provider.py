"""A second calendar provider, for the tests' own wiring only (EKO-5-01 K-07, ADR-0006-C28).

It implements the provider-neutral interface of `app.integrations.calendar` in memory and records
every call by operation name, so a test sees which operations a service, the worker or the API
reached. It opens no connection. No production setting selects it, and nothing under
`backend/app/` names it.
"""

import secrets
import urllib.parse
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Imported where used as well, so the tests that hold this fake collect before the interface
    # exists and fail on their own assertions.
    from app.integrations.calendar import EventContent, EventVersion, Grant, ProviderEvent

FAKE_SCOPES = frozenset({"fake:calendar"})
EVENT_OPERATIONS = ("create_event", "update_event", "delete_event", "read_event", "list_events")


@dataclass
class FakeProvider:
    calls: list[str] = field(default_factory=list)
    credentials_seen: list[str] = field(default_factory=list)
    granted: frozenset[str] = FAKE_SCOPES
    refresh_outcome: str = "accept"
    revoke_outcome: str = "accept"
    issued: dict[str, str] = field(default_factory=dict)

    @property
    def scopes(self) -> frozenset[str]:
        return FAKE_SCOPES

    def consent_url(self, state: str, challenge: str) -> str:
        self.calls.append("consent_url")
        query = urllib.parse.urlencode({"state": state, "challenge": challenge})
        return f"https://calendar-provider.invalid/authorize?{query}"

    def issue(self) -> str:
        code = f"fake-code-{secrets.token_urlsafe(8)}"
        self.issued[code] = f"fake-credential-{secrets.token_urlsafe(8)}"
        return code

    def exchange(self, code: str, verifier: str) -> "Grant":
        from app.integrations.calendar import Grant, GrantRefused

        self.calls.append("exchange")
        credential = self.issued.pop(code, None)
        if credential is None or not verifier:
            raise GrantRefused
        return Grant(credential=credential, scopes=self.granted, revocable=credential)

    def _outcome(self, outcome: str) -> None:
        from app.integrations.calendar import GrantRefused, ProviderUnavailable

        if outcome == "refuse":
            raise GrantRefused
        if outcome == "unavailable":
            raise ProviderUnavailable(None)

    def refresh(self, credential: str) -> None:
        self.calls.append("refresh")
        self.credentials_seen.append(credential)
        self._outcome(self.refresh_outcome)

    def revoke(self, credential: str) -> None:
        self.calls.append("revoke")
        self.credentials_seen.append(credential)
        self._outcome(self.revoke_outcome)

    def create_event(
        self, credential: str, event_id: str, content: "EventContent"
    ) -> "EventVersion":
        from app.integrations.calendar import EventVersion

        self.calls.append("create_event")
        return EventVersion(event_id=event_id, version="1", updated_at=datetime.now(UTC))

    def update_event(
        self, credential: str, event_id: str, content: "EventContent", version: str
    ) -> "EventVersion":
        from app.integrations.calendar import EventVersion

        self.calls.append("update_event")
        return EventVersion(event_id=event_id, version="2", updated_at=datetime.now(UTC))

    def delete_event(self, credential: str, event_id: str) -> None:
        self.calls.append("delete_event")

    def read_event(self, credential: str, event_id: str) -> "ProviderEvent | None":
        self.calls.append("read_event")
        return None

    def list_events(
        self, credential: str, marker: str, *, ends_after: datetime
    ) -> "list[ProviderEvent]":
        # Holds no events, so the window bound filters nothing; refused without an offset.
        if ends_after.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        self.calls.append("list_events")
        return []

    def event_calls(self) -> list[str]:
        return [call for call in self.calls if call in EVENT_OPERATIONS]
