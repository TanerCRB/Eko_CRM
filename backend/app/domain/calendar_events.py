"""A visit's event in its owner's calendar, as the application decides it (EKO-5-02; VIS-1, VIS-3,
VIS-6, VIS-7, PRH-1; ADR-0006 *Event content*, *Recognising the application's events*, *Retry of
Unsynchronised visits*; the 2026-10-29 addendum, Q-01; the EKO-5-02 addendum draft).

The event's fields from the visit and its customer, the event identifier and the marker, the
states of an event record and the kinds of a visit job. Nothing here knows a provider: the
provider's field names live in its adapter under `app.integrations`.
"""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID

from app.domain.customers import Address

TITLE_PREFIX = "Wizyta: "
# The prefix's environment part: enough of the identifier's digest to keep environments apart.
_ENVIRONMENT_DIGEST_BYTES = 10
# Between the prefix and the random part; the provider accepts the base32hex alphabet only.
DELIMITER = "v"
_RANDOM_BYTES = 16
# ADR-0006 *Retry*: a change not confirmed within 1 minute of its commit flags the visit.
NOT_CONFIRMED_AFTER = timedelta(minutes=1)
# Q-A7 A as decided by D-7 on #329: a removal not carried out is retried every 24 hours only.
REMOVAL_RETRY = timedelta(hours=24)
# EKO-5-03, amendment of 2026-12-14 (R-03): a poll lists only the events ending after its own
# instant less this; a tracked Planned event outside the window is read directly.
LIST_WINDOW = timedelta(days=1)
# EKO-5-05 (C-8 A on #379): the relink comparison lists the owner's whole marked history, past and
# planned alike, from a lower bound on the event's end fixed before any event the application can
# have written; passed as the list's existing `ends_after`.
COMPARISON_FLOOR = datetime(1970, 1, 1, tzinfo=UTC)


class EventState(StrEnum):
    """The stored state of an event record (the addendum draft, *Schema and categories*)."""

    # Written with the create's job; until the provider confirms the create (ADR-0006 *A record
    # counts once Google confirms it*).
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DELETED = "deleted"
    # A deletion the provider refused, retried every 24 hours (Q-A7 A, D-7 on #329).
    REMOVAL_NOT_CARRIED_OUT = "removal_not_carried_out"


class JobKind(StrEnum):
    CREATE = "create_event"
    UPDATE = "update_event"
    DELETE = "delete_event"


def _base32hex(raw: bytes) -> str:
    return base64.b32hexencode(raw).decode("ascii").rstrip("=").lower()


def event_prefix(environment: str, visit_id: UUID) -> str:
    """The part of every identifier chosen for this visit in this environment, derived from the
    environment identifier and the visit's opaque identifier alone (Q-01); no customer value."""
    digest = hashlib.sha256(environment.encode("utf-8")).digest()[:_ENVIRONMENT_DIGEST_BYTES]
    return _base32hex(digest) + visit_id.hex


def new_event_id(environment: str, visit_id: UUID) -> str:
    """A new create's identifier: the prefix, the delimiter and a random part, in the base32hex
    alphabet the provider accepts (lower case, `0-9a-v`); kept across that create's retries."""
    return (
        event_prefix(environment, visit_id)
        + DELIMITER
        + _base32hex(secrets.token_bytes(_RANDOM_BYTES))
    )


def marker(environment: str, visit_id: UUID) -> str:
    """The marker an application event carries: the environment and the visit identifier."""
    return f"{environment}:{visit_id}"


def environment_of(event_marker: str) -> str:
    """The environment part of a marker, the value of the environment key every event also
    carries since EKO-5-03 (Q-A1 A); empty for a value that is no marker."""
    return event_marker.rpartition(":")[0]


def title_of(name: str) -> str:
    return TITLE_PREFIX + name


def _given(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    return value


def location_of(own_address: str | None, address: Address, country: str) -> str | None:
    """The visit's own address if given, else the customer's: street and number, postal code with
    the town, and the country; never the voivodeship or county. None when neither holds a street,
    a postal code or a town: a country alone is no location (Q-2 A)."""
    own = _given(own_address)
    if own is not None:
        return own
    street, postal, town = (_given(v) for v in (address.street, address.postal_code, address.town))
    if street is None and postal is None and town is None:
        return None
    place = " ".join(part for part in (postal, town) if part is not None)
    return ", ".join(part for part in (street, place or None, country) if part)


def description_of(primary_phone: str | None) -> str:
    """The primary contact's phone alone; empty when no contact is primary or it is an e-mail."""
    return primary_phone or ""


@dataclass(frozen=True)
class EventFields:
    """What the provider holds of a visit's event: exactly the ADR-0006 *Event content* values
    that come from the visit and its customer."""

    title: str
    location: str | None
    description: str
    starts_at: datetime
    ends_at: datetime


def event_fields(
    name: str,
    own_address: str | None,
    address: Address,
    country: str,
    primary_phone: str | None,
    starts_at: datetime,
    ends_at: datetime,
) -> EventFields:
    return EventFields(
        title=title_of(name),
        location=location_of(own_address, address, country),
        description=description_of(primary_phone),
        starts_at=starts_at,
        ends_at=ends_at,
    )


def provider_time_change(
    read_starts_at: datetime,
    read_ends_at: datetime,
    read_updated_at: datetime,
    synced_starts_at: datetime | None,
    synced_ends_at: datetime | None,
    written_updated_at: datetime | None,
    sending_starts_at: datetime | None,
    sending_ends_at: datetime | None,
) -> bool:
    """Whether a read shows a time change made in the provider and not the application's own
    write (EKO-5-03, ADR-0006 *Change detection*): `changed_in_provider`, unless the read holds
    exactly the times an update of the application is sending, whose answer is not recorded yet
    (R-01)."""
    if not changed_in_provider(
        read_starts_at, read_ends_at, read_updated_at,
        synced_starts_at, synced_ends_at, written_updated_at,
    ):  # fmt: skip
        return False
    if sending_starts_at is None or sending_ends_at is None:
        return True
    return (read_starts_at, read_ends_at) != (sending_starts_at, sending_ends_at)


def holdable(starts_at: datetime, ends_at: datetime, all_day: bool) -> bool:
    """Whether a provider's time is one a visit can hold (ADR-0006 *What does not flow back*; the
    EKO-5-03 addendum draft, section 4): a timed event whose end is after its start."""
    return not all_day and ends_at > starts_at


def changed_in_provider(
    read_starts_at: datetime,
    read_ends_at: datetime,
    read_updated_at: datetime,
    synced_starts_at: datetime | None,
    synced_ends_at: datetime | None,
    written_updated_at: datetime | None,
) -> bool:
    """Whether a read shows a time change made in the provider: the start or the end differs from
    the last synchronised values while `updated` is not the application's own last write
    (ADR-0006 *Read before write*; the 2026-10-29 addendum, R-11). A change to any other field
    moves `updated` alone and is not one."""
    if read_updated_at == written_updated_at:
        return False
    return (read_starts_at, read_ends_at) != (synced_starts_at, synced_ends_at)
