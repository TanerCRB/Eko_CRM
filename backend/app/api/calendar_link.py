"""The caller's own calendar link: start, complete, read the status and unlink (EKO-5-01; ACC-2,
VIS-8; ADR-0006 *Who links*, *OAuth flow and scope*; the EKO-5-01 ADR-0006 addendum draft,
sections 1, 3 and 6).

The four operations are CRM-data class: none is listed as non-CRM or role-free, so the access
dependency refuses an administrator-only caller first (ADR-0003 addendum of 2026-11-16). Each
then needs `rep`: a caller without it is refused with 403 before its request is judged (C30,
Q-G3 A). The link is always the caller's own: its subject comes from the session, and no body or
query names a subject or a provider; any unknown key, `provider` included, is a 422 (C-1 A).

Since EKO-5-03 a fifth operation, `read`, asks the worker for an immediate read of the caller's own
calendar when a page that shows visits opens (ADR-0006 *When a page is opened*; the EKO-5-03
addendum draft, section 6): it needs `rep` as the others do, its body is an empty object, and it is
answered at once, success whether a read was started or not (inside the 30 seconds of an earlier
request of the same owner, or without a working link); the status read reports when the read
completed.

`start` answers the provider's consent URL (`consent_url`), the only answer that carries
`state` and the PKCE challenge. `complete` takes the code and `state` in its body, never in
the query: the single-page application's callback route replaces its location before it sends
them (ADR-0006 *Binding*, step 3). The status read sends nothing to the provider. No answer
carries a token, a code or a provider message. Every response carries `Cache-Control: no-store`
(`main.py`).
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictStr

from app.api.auth import Problem
from app.api.customers import RequestModel
from app.api.dependencies import get_clock, get_database
from app.auth.gate import SESSION_COOKIE, AccessFirstRoute, current_caller
from app.core.clock import Clock
from app.core.crypto import Sealer, digest
from app.data.calendar_links import CalendarLinkStore
from app.data.database import Database
from app.domain import calendar_link as rules
from app.domain.caller import Caller
from app.integrations.calendar import CalendarProvider
from app.services import calendar_link as service

router = APIRouter(route_class=AccessFirstRoute)

# Bounds on what a browser may send back: a provider's code and the `state` this backend issued
# (43 characters) fit well inside them.
CODE_LIMIT = 2048
STATE_LIMIT = 512


class NoQuery(BaseModel):
    """No operation takes a query parameter; any one is a 422 unknown field."""

    model_config = ConfigDict(extra="forbid")


class LinkStartIn(RequestModel):
    """An empty object: a link names no provider and no subject. An absent body is a 422, as on
    every operation that takes one (ADR-0005-C2)."""


class LinkCompleteIn(RequestModel):
    """What the provider handed the callback page. Missing, `null`, empty or overlong is a 422,
    and the link transaction stays usable for a correct retry."""

    code: Annotated[StrictStr, Field(min_length=1, max_length=CODE_LIMIT)]
    state: Annotated[StrictStr, Field(min_length=1, max_length=STATE_LIMIT)]


class LinkStartOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_url: str


class LinkStatusOut(BaseModel):
    """`access_lost` is the one status the reconnect notice is shown for (VIS-8); an unlinked
    link, its revocation pending or not, reads as `not_linked`. `held` (EKO-5-02, Q-A5 A): the
    link is stored but not used, because its owner already has a confirmed event and the relink
    comparison is not built; nothing reaches the calendar until EKO-5-05/EKO-5-06."""

    model_config = ConfigDict(extra="forbid")

    status: rules.LinkStatus


class LinkStatusReadOut(LinkStatusOut):
    """The status read (EKO-5-03, Q-A4 A): `last_read_at` is the instant the worker last
    completed a read of the caller's own calendar, absent before the first one since the link was
    made; a page that asked for a read reads its visits again once it advances."""

    last_read_at: AwareDatetime | None = None


class CalendarReadIn(RequestModel):
    """An empty object: a read names no subject, owner, visit or provider; any key is a 422."""


class CalendarReadOut(BaseModel):
    """`started` is false when no read was started: the caller asked within the last 30 seconds,
    from any session, or has no working link. Either way the page goes on. `requested_at` is the
    instant of the request standing for the caller, this one's or the earlier one's; the read
    carrying it is done once the status read's `last_read_at` is at or after it. Absent without
    a working link."""

    model_config = ConfigDict(extra="forbid")

    started: bool
    requested_at: AwareDatetime | None = None


class UnlinkOut(BaseModel):
    """`access` is `withdrawn` when the provider confirmed or no access was held, `pending` while
    the worker retries the revocation, and `remove_by_hand` when the stored token could not be
    opened: the owner removes the access in their provider account (ADR-0006-C4)."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["not_linked"]
    access: rules.Withdrawal


_REFUSALS: dict[int | str, dict[str, Any]] = {
    401: {"model": Problem},
    403: {"model": Problem},
    503: {"model": Problem},
}
_LINK_REFUSALS: dict[int | str, dict[str, Any]] = {
    **_REFUSALS,
    # `link refused`, or `try again later` while an earlier revocation is unconfirmed.
    409: {"model": Problem},
}


def link_owner(caller: Annotated[Caller, Depends(current_caller)]) -> str:
    """The caller's subject, once the caller holds `rep`."""
    return rules.link_owner(caller)


def session_hash(request: Request, owner: Annotated[str, Depends(link_owner)]) -> str:
    """The stored hash of the session the access dependency resolved for this request."""
    return digest(request.cookies.get(SESSION_COOKIE, ""))


def link_store(database: Annotated[Database, Depends(get_database)]) -> CalendarLinkStore:
    return CalendarLinkStore(database)


def calendar_provider(request: Request) -> CalendarProvider:
    provider: CalendarProvider = request.app.state.calendar_provider
    return provider


def token_sealer(request: Request) -> Sealer:
    sealer: Sealer = request.app.state.calendar_sealer
    return sealer


Owner = Annotated[str, Depends(link_owner)]
Session = Annotated[str, Depends(session_hash)]
Store = Annotated[CalendarLinkStore, Depends(link_store)]
Provider = Annotated[CalendarProvider, Depends(calendar_provider)]
TokenSealer = Annotated[Sealer, Depends(token_sealer)]
CurrentClock = Annotated[Clock, Depends(get_clock)]
NoParameters = Annotated[NoQuery, Query()]


@router.post(
    "/calendar-link/start",
    operation_id="calendar_link_start",
    response_model=LinkStartOut,
    responses=_LINK_REFUSALS,
)
def start(
    owner: Owner,
    session: Session,
    query: NoParameters,
    store: Store,
    provider: Provider,
    sealer: TokenSealer,
    clock: CurrentClock,
    body: LinkStartIn,
) -> LinkStartOut:
    url = service.start(store, provider, sealer, clock, owner, session)
    return LinkStartOut(consent_url=url)


@router.post(
    "/calendar-link/complete",
    operation_id="calendar_link_complete",
    response_model=LinkStatusOut,
    responses=_LINK_REFUSALS,
)
def complete(
    owner: Owner,
    session: Session,
    query: NoParameters,
    body: LinkCompleteIn,
    store: Store,
    provider: Provider,
    sealer: TokenSealer,
    clock: CurrentClock,
) -> LinkStatusOut:
    linked = service.complete(store, provider, sealer, clock, owner, session, body.code, body.state)
    return LinkStatusOut(status=linked)


@router.get(
    "/calendar-link",
    operation_id="calendar_link_status",
    response_model=LinkStatusReadOut,
    response_model_exclude_none=True,
    responses=_REFUSALS,
)
def read_status(owner: Owner, query: NoParameters, store: Store) -> LinkStatusReadOut:
    found = service.status_and_last_read(store, owner)
    return LinkStatusReadOut(status=found.status, last_read_at=found.last_read_at)


@router.post(
    "/calendar-link/read",
    operation_id="calendar_link_read",
    response_model=CalendarReadOut,
    response_model_exclude_none=True,
    responses=_REFUSALS,
)
def request_read(
    owner: Owner, query: NoParameters, body: CalendarReadIn, store: Store, clock: CurrentClock
) -> CalendarReadOut:
    """An immediate read of the caller's own calendar, by the worker; answered at once."""
    asked = service.request_read(store, clock, owner)
    return CalendarReadOut(started=asked.started, requested_at=asked.requested_at)


@router.delete(
    "/calendar-link",
    operation_id="calendar_link_unlink",
    response_model=UnlinkOut,
    responses=_REFUSALS,
)
def unlink(
    owner: Owner,
    query: NoParameters,
    store: Store,
    provider: Provider,
    sealer: TokenSealer,
    clock: CurrentClock,
) -> UnlinkOut:
    withdrawal = service.unlink(store, provider, sealer, clock, owner)
    return UnlinkOut(status="not_linked", access=withdrawal)
