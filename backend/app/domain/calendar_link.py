"""A staff member's calendar link, as the application knows it (EKO-5-01; ADR-0006 *Who links*,
*OAuth flow and scope*, *Token storage*, *Retry*; the EKO-5-01 ADR-0006 addendum draft, sections
3 to 6).

The link's states as stored, the status a caller reads, the time limits of a link transaction and
of the link check, the revocation retry's waits, and who may act on a link. Nothing here knows a
provider: the provider's own names live in its adapter under `app.integrations`.
"""

from datetime import timedelta
from enum import StrEnum

from app.domain.caller import Caller, Role
from app.domain.ownership import NotPermitted


class LinkState(StrEnum):
    """The stored link state (ADR-0006 *Token storage*)."""

    LINKED = "linked"
    ACCESS_LOST = "access_lost"
    # From an unlink until the provider confirms the revocation: the token is held for the
    # revocation only (the addendum draft, section 3).
    UNLINKED = "unlinked"
    # EKO-5-02 (C-3 A, Q-A5 A): a link completed by an owner with a confirmed event record, never
    # polled or used. Since EKO-5-05 (C-6 A on #379) it gets no request but its relink
    # comparison's, which stores it "linked" when it finds some of the owner's confirmed events,
    # and leaves it held when it finds none (until EKO-5-09).
    HELD_UNUSED = "held_unused"


class LinkStatus(StrEnum):
    """What the owner reads: an unlinked record is "not linked", like no record at all; a held
    link reads "held" (EKO-5-02, Q-A5 A)."""

    NOT_LINKED = "not_linked"
    LINKED = "linked"
    ACCESS_LOST = "access_lost"
    HELD = "held"


def status_of(state: LinkState | None) -> LinkStatus:
    if state == LinkState.LINKED:
        return LinkStatus.LINKED
    if state == LinkState.ACCESS_LOST:
        return LinkStatus.ACCESS_LOST
    if state == LinkState.HELD_UNUSED:
        return LinkStatus.HELD
    return LinkStatus.NOT_LINKED


class Withdrawal(StrEnum):
    """What an unlink did about the access the provider granted (ADR-0006 *When a stored token
    is deleted*): withdrawn (confirmed, already gone, or none held), pending (retried by the
    worker), or to be removed by hand (a token the key in use cannot open, ADR-0006-C4)."""

    WITHDRAWN = "withdrawn"
    PENDING = "pending"
    REMOVE_BY_HAND = "remove_by_hand"


# ADR-0006 *Binding to the rep's own session*: single use, and no later than 10 minutes.
TRANSACTION_VALIDITY = timedelta(minutes=10)
# The addendum draft, section 5: each working link is checked at least every 2 minutes. The
# interval leaves the worker's wake-up and the request itself inside that bound.
CHECK_INTERVAL = timedelta(seconds=100)
CHECK_BOUND = timedelta(minutes=2)
# ADR-0006 *When a page is opened* (EKO-5-03, Q-A3 A): at most one page-open read is started per
# owner in any 30 seconds, whatever the number of sessions.
READ_LIMIT = timedelta(seconds=30)
# ADR-0006 *Retry* cadence for a revocation (the addendum draft, section 4) and, since EKO-5-05
# (C-5 A on #379), for a relink comparison that failed.
FIRST_RETRY = timedelta(seconds=30)
LONGEST_RETRY = timedelta(minutes=15)


def transaction_valid_at(age: timedelta) -> bool:
    return timedelta(0) <= age < TRANSACTION_VALIDITY


def retry_wait(failed_attempts: int, asked: timedelta | None = None) -> timedelta:
    """The wait after the given number of failed attempts: 30 s, doubling up to 15 minutes, then
    15 minutes; at least as long as the provider asked after a rate limit."""
    doublings = min(max(failed_attempts - 1, 0), 16)
    wait = min(FIRST_RETRY * (1 << doublings), LONGEST_RETRY)
    if asked is not None and asked > wait:
        return asked
    return wait


def link_owner(caller: Caller) -> str:
    """Link, relink, unlink, the status read and, since EKO-5-03, the page-open read need `rep`
    (the addendum draft, section 6, C30; Q-G3 A; the EKO-5-03 addendum draft, section 9); the link
    is always the caller's own, named by the session's subject only."""
    if Role.REP not in caller.roles:
        raise NotPermitted
    return caller.subject


class LinkRefused(Exception):
    """A completion that stores nothing: no live transaction of this session for this `state`,
    one too old, a code the provider refused, or a grant other than exactly the decided scope."""


class TryLater(Exception):
    """A link or relink while the owner's earlier revocation is unconfirmed (Q-A3 A)."""


class ProviderDown(Exception):
    """The provider could not be reached, or failed, while a request waited on it."""
