"""Note use cases (EKO-4-03): add a note to a visit or to a customer, list the notes of a visit or
of a customer, and edit a note's text.

Each receives the caller value and takes its scope only from `app.domain.ownership`, so the
ownership and authorship rules are decided there and applied by `app.data.notes`; nothing here
compares an owner or an author (ADR-0003-C45, C46). The author is the caller's subject, the mark
is decided from the caller value and the creation instant comes from the injected clock, read once
per operation (ADR-0002-C13); none is ever a request value.

A note on a visit answers in the order C45 fixes, after the body was judged: the `rep`
requirement (403), the visit under the caller's own records and, for a caller holding `rep` without
`manager`, on its own customer (404 for a visit it cannot read, 403 for one it can: C45 as restated
by EKO-3-07, G-10 A). A note on a customer: the visibility scope (403), the
customer under it (404). An edit: the visibility scope (403), the note under the note scope (404),
a note in that scope the caller did not author (403, ADR-0003-C46).
"""

from uuid import UUID

from app.core.clock import Clock
from app.data.notes import NoteStore
from app.data.visits import VisitStore
from app.domain.caller import Caller
from app.domain.customers import CustomerNotFound
from app.domain.notes import (
    NotEdited,
    NoteDraft,
    NoteNotFound,
    ShownNote,
    manager_mark,
    shown,
)
from app.domain.ownership import (
    NotPermitted,
    note_authorship,
    note_scope,
    refused_write_scope,
    visit_customer_condition,
    visit_note_scope,
)
from app.domain.visits import VisitNotFound


def _draft(caller: Caller, text: str, clock: Clock) -> NoteDraft:
    return NoteDraft(text=text, by_manager=manager_mark(caller), created_at=clock.now())


def add_to_visit(
    store: NoteStore,
    visits: VisitStore,
    caller: Caller,
    visit_id: UUID,
    text: str,
    clock: Clock,
) -> ShownNote:
    scope = visit_note_scope(caller)
    written = store.create_on_visit(
        scope,
        visit_customer_condition(caller),
        note_authorship(caller),
        visit_id,
        _draft(caller, text, clock),
    )
    if written is None:
        # A visit the caller can still read is not permitted; one it cannot is missing (G-10 A).
        if visits.find(refused_write_scope(caller), visit_id) is not None:
            raise NotPermitted
        raise VisitNotFound
    return shown(written, caller)


def add_to_customer(
    store: NoteStore, caller: Caller, customer_id: UUID, text: str, clock: Clock
) -> ShownNote:
    scope = note_scope(caller)
    written = store.create_on_customer(
        scope, note_authorship(caller), customer_id, _draft(caller, text, clock)
    )
    if written is None:
        raise CustomerNotFound
    return shown(written, caller)


def list_for_visit(store: NoteStore, caller: Caller, visit_id: UUID) -> list[ShownNote]:
    found = store.find_for_visit(note_scope(caller), visit_id)
    if found is None:
        raise VisitNotFound
    return [shown(note, caller) for note in found]


def list_for_customer(store: NoteStore, caller: Caller, customer_id: UUID) -> list[ShownNote]:
    found = store.find_for_customer(note_scope(caller), customer_id)
    if found is None:
        raise CustomerNotFound
    return [shown(note, caller) for note in found]


def edit_note(store: NoteStore, caller: Caller, note_id: UUID, text: str) -> ShownNote:
    """The note's text only; its author, links, instant and mark stay as written."""
    result = store.edit(note_scope(caller), note_authorship(caller), note_id, text)
    if result is NotEdited.MISSING:
        raise NoteNotFound
    if result is NotEdited.NOT_AUTHOR:
        raise NotPermitted
    return shown(result, caller)
