"""The provider-neutral calendar-provider interface (EKO-5-01; the ADR-0006 addendum draft of
EKO-5-01, section 1, ADR-0006-C28; G-5 A, Q-A1 A).

Services, the worker's job code and the API depend on this module only. It declares linking (the
authorization request and the code exchange), the refresh that checks a link, the revocation, and
the event operations EKO-5-02 and EKO-5-03 fill in. Its types name no provider, host, scope or
provider field. The one implementation lives in its own package beside this module; only
`app/main.py` and `app/worker.py` build it and hand it inward.

A credential is the long-lived secret a grant leaves with the application; it reaches the
database only sealed, and nothing here logs or returns it.

EKO-5-02 adds, additively (C-1 A; its ADR-0006 addendum draft, section 6), the four neutral outcomes
only the event operations raise; the link, refresh and revocation keep their two. EKO-5-03 appends
one field to `ProviderEvent`, telling an all-day event (its ADR-0006 addendum draft, section 4,
Q-A2 A; ADR-0006-C36 restated), and fills in `list_events`.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class GrantRefused(Exception):
    """The provider answered that the grant, or the code, is not valid (expired or revoked)."""


class ProviderUnavailable(Exception):
    """The provider could not be reached, failed, or limited the rate; nothing is known about
    the grant. `retry_after` is the wait the provider asked for, in seconds, when it named one."""

    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__()
        self.retry_after = retry_after


class EventExists(Exception):
    """A create named an identifier the calendar already holds (EKO-5-02)."""


class VersionRefused(Exception):
    """A conditional update was refused: the event changed after the version read (EKO-5-02)."""


class EventGone(Exception):
    """The event is deleted or absent (EKO-5-02)."""


class EventRejected(Exception):
    """A refusal of the request itself that cannot succeed on retry, a rate limit excluded
    (EKO-5-02)."""


@dataclass(frozen=True)
class Grant:
    """What a code exchange gave: the credential to keep (None when the provider issued none),
    the scopes the provider reports as granted, and what a revocation of this grant sends."""

    credential: str | None
    scopes: frozenset[str]
    revocable: str

    def __repr__(self) -> str:
        return f"Grant(scopes={sorted(self.scopes)!r})"


@dataclass(frozen=True)
class EventContent:
    """The fields of an application event as the provider receives them (EKO-5-02)."""

    title: str
    description: str
    location: str | None
    starts_at: datetime
    ends_at: datetime
    # This environment's marker, by which the application recognises its own events.
    marker: str


@dataclass(frozen=True)
class EventVersion:
    event_id: str
    version: str
    updated_at: datetime


@dataclass(frozen=True)
class ProviderEvent:
    event_id: str
    version: str
    starts_at: datetime
    ends_at: datetime
    cancelled: bool
    updated_at: datetime
    marker: str | None
    # EKO-5-03: the start or the end is a date without a time; its instants are then that date's
    # local midnight and are never a time the visit can hold.
    all_day: bool


class CalendarProvider(Protocol):
    """One calendar provider. Every call is bounded in time; a refusal of the grant raises
    `GrantRefused`, any other failure `ProviderUnavailable`; an event operation also raises
    `EventExists`, `VersionRefused`, `EventGone` or `EventRejected` (EKO-5-02)."""

    @property
    def scopes(self) -> frozenset[str]:
        """The one set of scopes a grant must equal exactly to be kept."""
        ...

    def consent_url(self, state: str, challenge: str) -> str:
        """Where the browser goes for consent; carries `state` and the S256 challenge."""
        ...

    def exchange(self, code: str, verifier: str) -> Grant: ...

    def refresh(self, credential: str) -> None:
        """A refresh made for the link check; the short-lived token it yields is dropped."""
        ...

    def revoke(self, credential: str) -> None:
        """Returns once the provider confirms; `GrantRefused` when the grant is already gone."""
        ...

    def create_event(self, credential: str, event_id: str, content: EventContent) -> EventVersion:
        """Under the caller-chosen identifier (EKO-5-02)."""
        ...

    def update_event(
        self, credential: str, event_id: str, content: EventContent, version: str
    ) -> EventVersion:
        """Conditional on the version last read (EKO-5-02)."""
        ...

    def delete_event(self, credential: str, event_id: str) -> None: ...

    def read_event(self, credential: str, event_id: str) -> ProviderEvent | None: ...

    def list_events(
        self, credential: str, marker: str, *, ends_after: datetime
    ) -> list[ProviderEvent]:
        """The live events carrying this environment's marker and ending after `ends_after`, every
        page of that window read (EKO-5-03; the amendment of 2026-12-14): `marker` is the
        environment identifier the environment key holds; `ends_after` is an instant with its
        offset, the same bound on every page. A list that fails, or that the provider answers
        "not found", raises `ProviderUnavailable`, never an empty list."""
        ...
