"""Customer use cases (EKO-3-01): create, read by identifier, and the list, searched and filtered
by owner since EKO-3-04; edit, archive, restore and the list's state filter since EKO-3-05.

Each receives the caller value and takes its scope only from `app.domain.ownership`, so the
ownership rule is decided there and applied by `app.data.customers`; nothing here compares an
owner (ADR-0003 addendum of EKO-3-01, section 2). A change takes the visibility scope, never the
creation scope (EKO-3-05 Q-3 A, ADR-0003-C41): the manager changes any customer, a rep its own.
A create or an edit refused for a taken NIP (EKO-3-03; ADR-0003-C40) names the stored customer
only to a caller that rule gives a reference.

A create or an edit that succeeds is then looked up for likely duplicates (EKO-3-09, CUS-7): last,
after its commit, under the caller's visibility scope (A-2 A), never the creation or the
reference scope. A refusal never reaches the lookup. A failure of the lookup alone answers the
save without it (G-4 A).

A reassignment (EKO-3-07, CUS-10) is the manager's: who may call it is decided once, by the route's
manager check on the token verified for the request, before the body is read; nothing here reads a
role. The customers are selected under the caller's visibility scope, and the one instant that
decides which visits are future is read once from the injected clock (ADR-0002-C13).
"""

import logging
from uuid import UUID

from app.core.clock import Clock
from app.data.customers import CustomerStore
from app.data.sessions import StorageUnavailable
from app.domain.caller import Caller
from app.domain.customers import (
    Archiver,
    Customer,
    CustomerArchived,
    CustomerDraft,
    CustomerNotFound,
    CustomerSearch,
    CustomerSummary,
    HeldValues,
    NipTaken,
    NotReassigned,
    Reassignment,
    Saved,
    TargetRefused,
    Unchanged,
)
from app.domain.notes import manager_mark
from app.domain.ownership import creation_scope, reference_scope, visibility_scope

logger = logging.getLogger(__name__)


def create_customer(store: CustomerStore, caller: Caller, draft: CustomerDraft) -> Saved:
    """`creation_scope` decides first, so a caller without `rep` is refused before any NIP is
    judged. A taken NIP is refused by the insert; the stored customer is then read under the
    reference scope, never under the caller's own (ADR-0003-C38)."""
    scope = creation_scope(caller)
    try:
        created = store.create(scope, draft)
    except NipTaken:
        raise _with_reference(store, caller, draft) from None
    return _warned(store, caller, created, None)


def read_customer(store: CustomerStore, caller: Caller, customer_id: UUID) -> Customer:
    return _found(store.find(visibility_scope(caller), customer_id))


def edit_customer(
    store: CustomerStore, caller: Caller, customer_id: UUID, draft: CustomerDraft, clock: Clock
) -> Saved:
    """The whole customer replaced by `draft`; an archived one is refused, but only once the
    scope selected it, so another rep's customer is missing whatever its state (G-4 A). A NIP
    another customer holds is refused only for a target inside the scope and active, by the
    scoped `UPDATE` itself, and answered exactly as create's (ADR-0003-C40). A value the
    customer already held does not warn again (EKO-3-09 G-5 A). The instant, read once, is the
    one the calendar jobs of the edit carry (EKO-5-02)."""
    try:
        edited = store.edit(visibility_scope(caller), customer_id, draft, clock.now())
    except NipTaken:
        # The same reference rule as create's; never the caller's visibility scope (C40).
        raise _with_reference(store, caller, draft) from None
    if edited is Unchanged.MISSING:
        raise CustomerNotFound
    if edited is Unchanged.ARCHIVED:
        raise CustomerArchived
    return _warned(store, caller, edited.customer, edited.held)


def _warned(
    store: CustomerStore, caller: Caller, saved: Customer, held: HeldValues | None
) -> Saved:
    """The committed save with its likely duplicates in the caller's visibility scope; without
    them when the lookup fails, whose error type the store has already logged (G-4 A)."""
    try:
        found = store.likely_duplicates(visibility_scope(caller), saved, held)
    except StorageUnavailable:
        logger.warning("likely-duplicate lookup failed; the save is answered without it")
        found = ()
    return Saved(saved, found)


def archive_customer(
    store: CustomerStore, caller: Caller, customer_id: UUID, clock: Clock
) -> Customer:
    """Archived at the clock's instant, read once: the archived state, the Planned cut-off of
    its visits and the instant of each action it cancels (EKO-4-06, ADR-0002-C13). A repeat
    succeeds, keeps the first instant (K-04) and cancels nothing further. The caller archives
    under its visibility scope, and is recorded with its manager mark as the changer of each
    action cancelled (G-3 A)."""
    archiver = Archiver(caller.subject, manager_mark(caller))
    return _found(store.archive(visibility_scope(caller), customer_id, clock.now(), archiver))


def restore_customer(store: CustomerStore, caller: Caller, customer_id: UUID) -> Customer:
    """Active again; restoring an active customer succeeds and changes nothing (K-04)."""
    return _found(store.restore(visibility_scope(caller), customer_id))


def reassign_customers(
    store: CustomerStore, caller: Caller, reassignment: Reassignment, clock: Clock
) -> None:
    """The named customers, their future visits and their open actions to the target, all or
    nothing (C-3 A): a refused target is 409, any named customer outside the scope or nowhere the
    missing customer's 404, and either changes nothing."""
    refused = store.reassign(visibility_scope(caller), reassignment, clock.now())
    if refused is NotReassigned.TARGET:
        raise TargetRefused
    if refused is NotReassigned.MISSING:
        raise CustomerNotFound


def list_customers(
    store: CustomerStore, caller: Caller, search: CustomerSearch
) -> list[CustomerSummary]:
    """The caller's scope, narrowed by the search; a request value never becomes the scope, so a
    rep naming another owner gets the answer of a search that matches nothing (G-3 A)."""
    return store.find_all(visibility_scope(caller), search)


def _found(customer: Customer | None) -> Customer:
    if customer is None:
        raise CustomerNotFound
    return customer


def _with_reference(store: CustomerStore, caller: Caller, draft: CustomerDraft) -> NipTaken:
    """The NIP-taken refusal, naming the stored customer only under the reference scope: every
    record for a caller holding `manager`, none for any other (ADR-0003-C38, C40)."""
    reference = reference_scope(caller)
    nip = draft.tax_id.nip
    if reference is None or nip is None:
        return NipTaken()
    return NipTaken(store.find_by_nip(reference, nip))
