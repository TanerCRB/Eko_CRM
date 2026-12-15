"""Visits as the brief defines them (VIS-1 app side, VIS-3 location rule, VIS-9, VIS-10, VIS-13,
glossary *Visit*, *Visit states* and *Moved*) and the rules gate 1 of EKO-4-01 fixed (G-1 A to
G-4 A, G-8 A; A-1 A, A-3 A, A-4 A) and of EKO-4-02 (G-1 A, G-3 A, Q-1 A, Q-4 A).

A visit has exactly one customer and one owner, the rep that planned it, for life. Its start and
end are instants, resolved from Europe/Warsaw wall times by `app.domain.warsaw`. Cancelled is a
stored fact, final, and outranks the clock; otherwise the state is derived from the end instant
and "now", never stored: Planned until the end, Held from the end on (P2 `stateOf`: `end <= now`).
Moved is a stored flag, set by the first change of the start instant and never cleared. Its own
address, when given, is shown instead of the customer's; it holds no copy of a customer value, so
the customer's current address shows through (G-8 A).

Since EKO-5-03 (C-1 A, C-5 A; its addendum draft, section 1) Awaiting decision is a stored state,
set by the worker when the event of a Planned visit is found deleted in its owner's calendar; the
state reported is, in this order, Cancelled, Awaiting decision whatever the clock, Held from the
end on, Planned.

Since EKO-5-04 (VIS-11; its addendum draft, Q-A1 A, Q-A6 A) only the owner's decision leaves
Awaiting decision: a reschedule (new times, Moved, Planned again) or a cancel for good; a decision
on a visit that is not Awaiting decision is refused.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum, StrEnum
from uuid import UUID

from app.domain.customers import NFC_COMPOSITION_LIMIT, Address, given, stored_text

# K-03 (proposed bound, accepted at gate 1): counted on the trimmed NFC form.
OWN_ADDRESS_LIMIT = 200
OWN_ADDRESS_RAW_LIMIT = NFC_COMPOSITION_LIMIT * OWN_ADDRESS_LIMIT
END_NOT_AFTER_START = "the end is not after the start"


class VisitState(StrEnum):
    """The states the application reaches."""

    PLANNED = "planned"
    HELD = "held"
    CANCELLED = "cancelled"
    # EKO-5-03: the event of a Planned visit found deleted in the calendar, until a decision
    # (EKO-5-04).
    AWAITING_DECISION = "awaiting_decision"


def state_at(
    ends_at: datetime, now: datetime, cancelled: bool = False, awaiting_decision: bool = False
) -> VisitState:
    """Cancelled whatever the clock; else Awaiting decision whatever the clock (C-5 A); else Held
    from the end instant itself on, Planned before it, a visit in progress included."""
    if cancelled:
        return VisitState.CANCELLED
    if awaiting_decision:
        return VisitState.AWAITING_DECISION
    return VisitState.HELD if ends_at <= now else VisitState.PLANNED


class VisitNotFound(Exception):
    """No visit with this identifier is visible to the caller: missing and not visible are the
    same answer (ADR-0003 addendum of EKO-3-01, section 3; ADR-0003-C42)."""


class VisitHeld(Exception):
    """The caller's own visit has ended: it can only be cancelled (G-1 A). HTTP 409."""


class VisitCancelled(Exception):
    """The caller's own visit is cancelled, which is final (G-3 A). HTTP 409."""


class NotChanged(Enum):
    """Why a change wrote nothing once its body passed, judged in this order on the row the
    own-records statement selected: outside the scope or nowhere, cancelled, Held, or its
    customer archived (scope before state; Q-4 A)."""

    MISSING = "missing"
    CANCELLED = "cancelled"
    HELD = "held"
    ARCHIVED = "archived"


class NotAwaitingDecision(Exception):
    """The caller's own visit is not Awaiting decision (Planned, Held, Cancelled or already
    decided): a decision is refused and nothing changes (EKO-5-04, Q-A6 A). HTTP 409."""


class NotDecided(Enum):
    """Why a decision wrote nothing once its body passed, judged in this order on the row the
    own-records statement selected: outside the scope or nowhere, not Awaiting decision, or, for
    a reschedule, its customer archived (scope before state)."""

    MISSING = "missing"
    NOT_AWAITING = "not_awaiting"
    ARCHIVED = "archived"


class NotPlanned(Enum):
    """Why a create stored nothing once its body passed: the customer is outside the caller's own
    records or exists nowhere, or it is the caller's own and archived (scope before state)."""

    MISSING = "missing"
    ARCHIVED = "archived"


def own_address(raw: str | None) -> str | None:
    """Trimmed, then NFC, at most `OWN_ADDRESS_LIMIT` characters, stored as text; `None`, `""`
    and whitespace only are not given (K-03). The message never repeats the value."""
    value = given(raw)
    if value is None:
        return None
    address = stored_text(value.strip())
    if len(address) > OWN_ADDRESS_LIMIT:
        raise ValueError(f"at most {OWN_ADDRESS_LIMIT} characters")
    return address


def check_end_after_start(starts_at: datetime, ends_at: datetime) -> None:
    """The resolved instants compared, never the wall times (ADR-0002 *Wall time*)."""
    if ends_at <= starts_at:
        raise ValueError(END_NOT_AFTER_START)


@dataclass(frozen=True)
class VisitDraft:
    """A visit as a create asks for it: every value judged, both times instants."""

    customer_id: UUID
    starts_at: datetime
    ends_at: datetime
    own_address: str | None

    def __post_init__(self) -> None:
        if self.starts_at.utcoffset() is None or self.ends_at.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        check_end_after_start(self.starts_at, self.ends_at)


@dataclass(frozen=True)
class VisitTimes:
    """A visit's new start and end, both judged instants, the end after the start."""

    starts_at: datetime
    ends_at: datetime

    def __post_init__(self) -> None:
        if self.starts_at.utcoffset() is None or self.ends_at.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        check_end_after_start(self.starts_at, self.ends_at)


@dataclass(frozen=True)
class VisitChange:
    """The whole visit as an edit states it (A-5 A): its times and its own address, `None` when
    not given (Q-3 A). Never its identifier, customer or owner."""

    times: VisitTimes
    own_address: str | None


@dataclass(frozen=True)
class VisitCustomer:
    """The customer values a visit is shown with (ADR-0003-C42: identifier, name and current
    address), read in the visit's statement (A-3 A). The name and every address part are `None`
    when the caller's scope does not hold the customer: a rep reading a visit it owns on a
    customer another rep owns sees the identifier alone (G-6 A; C42 as restated by EKO-3-07)."""

    id: UUID
    name: str | None
    address: Address


@dataclass(frozen=True)
class Visit:
    id: UUID
    customer: VisitCustomer
    starts_at: datetime
    ends_at: datetime
    own_address: str | None
    moved: bool
    cancelled: bool
    # Whether the visit's change could not yet be carried to its owner's calendar (VIS-7,
    # glossary *Unsynchronised*); set and cleared only by the worker (EKO-5-02, Q-A3 A).
    unsynchronised: bool = False
    # Its event was found deleted in the calendar while the visit was Planned (EKO-5-03); set
    # only by the worker, kept by every change.
    awaiting_decision: bool = False


@dataclass(frozen=True)
class ShownVisit:
    """A visit with its state at the instant it was read."""

    visit: Visit
    state: VisitState


def shown(visit: Visit, now: datetime) -> ShownVisit:
    return ShownVisit(visit, state_at(visit.ends_at, now, visit.cancelled, visit.awaiting_decision))
