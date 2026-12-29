"""Visit use cases (EKO-4-01): plan a visit, read one by identifier, and list the caller's visits,
all of them or those of a period of Europe/Warsaw dates; since EKO-4-02, edit (move), reschedule
and cancel one.

Each receives the caller value and takes its scope only from `app.domain.ownership`, so the
ownership rule is decided there and applied by `app.data.visits`; nothing here compares an owner
(ADR-0003-C42). A create's answers come in the order C42 fixes: the creation scope (403 for a
caller without `rep`), the customer under the caller's own records (404), for an all-records
caller a customer it can read but does not own (403), and only then the own customer's archived
state (409). The state of every visit answered is derived from the injected clock, read once per
operation, never from the system time (ADR-0002-C13).

A change's answers come in the order ADR-0003-C44 fixes, after the body was judged: the change
scope (403 for a caller without `rep`), the visit under the caller's own records and, for a caller
holding `rep` without `manager`, on its own customer (404 for a visit it cannot read, 403 `not
permitted` for one it can: C44 as restated by EKO-3-07, G-10 A), and only then the own visit's
state, judged by the store on the row its scoped statement selected (409).

Since EKO-5-02 the store, built with the calendar queue, writes the calendar job of a change in the
change's own transaction, with this operation's instant; nothing here calls the calendar provider
(ADR-0006 *Background work*: only the worker does).

Since EKO-5-04 the owner's reschedule and cancel decisions on an Awaiting-decision visit answer in
the same order, their state answer last (409 `not awaiting decision`, and for the reschedule 409
`restore it first`), and the prompt read selects the caller's own visits under the very scope and
customer condition the decisions write under, never the visibility scope (ADR-0003-C57).
"""

from uuid import UUID

from app.core.clock import Clock
from app.data.customers import CustomerStore
from app.data.visits import VisitStore
from app.domain.caller import Caller
from app.domain.customers import CustomerArchived, CustomerNotFound
from app.domain.ownership import (
    NotPermitted,
    not_permitted_scope,
    own_records,
    refused_write_scope,
    visibility_scope,
    visit_change_scope,
    visit_creation_scope,
    visit_customer_condition,
)
from app.domain.visits import (
    NotAwaitingDecision,
    NotChanged,
    NotDecided,
    NotPlanned,
    ShownVisit,
    Visit,
    VisitCancelled,
    VisitChange,
    VisitDraft,
    VisitHeld,
    VisitNotFound,
    VisitTimes,
    shown,
)
from app.domain.warsaw import Period


def plan_visit(
    store: VisitStore, customers: CustomerStore, caller: Caller, draft: VisitDraft, clock: Clock
) -> ShownVisit:
    planned = store.create(visit_creation_scope(caller), draft, clock.now())
    if planned is NotPlanned.ARCHIVED:
        raise CustomerArchived
    if planned is NotPlanned.MISSING:
        # Asked only for a caller the ownership rule lets know (gate 1 A-2 A); a rep without
        # `manager` is answered as for a customer that exists nowhere.
        wider = not_permitted_scope(caller)
        if wider is not None and customers.find(wider, draft.customer_id) is not None:
            raise NotPermitted
        raise CustomerNotFound
    return shown(planned, clock.now())


def read_visit(store: VisitStore, caller: Caller, visit_id: UUID, clock: Clock) -> ShownVisit:
    found = store.find(visibility_scope(caller), visit_id)
    if found is None:
        raise VisitNotFound
    return shown(found, clock.now())


def list_visits(
    store: VisitStore, caller: Caller, period: Period | None, clock: Clock, own: bool = False
) -> list[ShownVisit]:
    """The caller's visible visits, narrowed by the period when one is given and, with `own`, to
    those the caller owns (EKO-4-14); a request value never becomes the scope."""
    found = store.find_all(visibility_scope(caller), period, own_records(caller) if own else None)
    now = clock.now()
    return [shown(visit, now) for visit in found]


def edit_visit(
    store: VisitStore, caller: Caller, visit_id: UUID, change: VisitChange, clock: Clock
) -> ShownVisit:
    """The whole visit as `change` states it (A-5 A); Moved when the start instant changes."""
    scope = visit_change_scope(caller)
    customer = visit_customer_condition(caller)
    now = clock.now()
    edited = store.edit(scope, customer, visit_id, change, now)
    return shown(_changed(store, caller, visit_id, edited), now)


def reschedule_visit(
    store: VisitStore, caller: Caller, visit_id: UUID, times: VisitTimes, clock: Clock
) -> ShownVisit:
    """The delete prompt's reschedule: new times, Moved whatever the start (Q-1 A)."""
    scope = visit_change_scope(caller)
    customer = visit_customer_condition(caller)
    now = clock.now()
    rescheduled = store.reschedule(scope, customer, visit_id, times, now)
    return shown(_changed(store, caller, visit_id, rescheduled), now)


def cancel_visit(store: VisitStore, caller: Caller, visit_id: UUID, clock: Clock) -> ShownVisit:
    """Cancelled, also as "did not happen" on a Held visit (VIS-13); a repeat answers the visit
    unchanged (A-7 A)."""
    scope = visit_change_scope(caller)
    now = clock.now()
    cancelled = store.cancel(scope, visit_customer_condition(caller), visit_id, now)
    if cancelled is None:
        raise _missing(store, caller, visit_id)
    return shown(cancelled, now)


def list_awaiting_decision(store: VisitStore, caller: Caller, clock: Clock) -> list[ShownVisit]:
    """The owner's prompt: the caller's own visits its decision could write, in start order, the
    identifier breaking ties; `rep` needed (Q-A3 A, Q-A4 A)."""
    scope = visit_change_scope(caller)
    customer = visit_customer_condition(caller)
    now = clock.now()
    return [shown(visit, now) for visit in store.find_awaiting_decision(scope, customer)]


def decide_reschedule_visit(
    store: VisitStore, caller: Caller, visit_id: UUID, times: VisitTimes, clock: Clock
) -> ShownVisit:
    """The owner's reschedule decision: new times, Moved, Planned again, a new event (VIS-11)."""
    scope = visit_change_scope(caller)
    customer = visit_customer_condition(caller)
    now = clock.now()
    decided = store.decide_reschedule(scope, customer, visit_id, times, now)
    return shown(_decided(store, caller, visit_id, decided), now)


def decide_cancel_visit(
    store: VisitStore, caller: Caller, visit_id: UUID, clock: Clock
) -> ShownVisit:
    """The owner's cancel decision: Cancelled for good, Moved unchanged, nothing sent (VIS-11)."""
    scope = visit_change_scope(caller)
    customer = visit_customer_condition(caller)
    now = clock.now()
    decided = store.decide_cancel(scope, customer, visit_id, now)
    return shown(_decided(store, caller, visit_id, decided), now)


def _decided(
    store: VisitStore, caller: Caller, visit_id: UUID, result: Visit | NotDecided
) -> Visit:
    if result is NotDecided.MISSING:
        raise _missing(store, caller, visit_id)
    if result is NotDecided.NOT_AWAITING:
        raise NotAwaitingDecision
    if result is NotDecided.ARCHIVED:
        raise CustomerArchived
    return result


def _changed(
    store: VisitStore, caller: Caller, visit_id: UUID, result: Visit | NotChanged
) -> Visit:
    if result is NotChanged.MISSING:
        raise _missing(store, caller, visit_id)
    if result is NotChanged.CANCELLED:
        raise VisitCancelled
    if result is NotChanged.HELD:
        raise VisitHeld
    if result is NotChanged.ARCHIVED:
        raise CustomerArchived
    return result


def _missing(store: VisitStore, caller: Caller, visit_id: UUID) -> Exception:
    """A visit the caller may not change: 403 `not permitted` when it can still read it, else the
    missing visit's 404 (ADR-0003-C44 as restated by EKO-3-07, G-10 A)."""
    if store.find(refused_write_scope(caller), visit_id) is not None:
        return NotPermitted()
    return VisitNotFound()
