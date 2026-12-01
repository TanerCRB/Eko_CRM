"""Notes: add one to a visit or to a customer, list a visit's or a customer's notes, and edit one
(EKO-4-03; NOT-1, NOT-2, VIS-12, ACC-4, ACC-5, ACC-6, PRH-6; the EKO-4-03 addenda's ADR-0003-C45,
C46 and ADR-0005-C25).

The handlers pass the caller value inward and decide nothing about ownership or authorship. A
request body is the note's text only: an author, a customer, a visit, a mark or a time is a 422
unknown field, so none is ever a request value. The text has a raw cap checked before trimming
and NFC, then is stored trimmed and NFC, at most 10 000 characters; a refusal names the field with
a fixed reason and never repeats the text (ADR-0005 PD-C3). Path parameters are UUIDs only
(ADR-0005-C13); no note text or name is ever in a URL.

A note answer carries the note's identifier, customer, visit identifier (or `null`), text,
creation instant (UTC, with its offset), the manager mark, its author's display name (or `null`),
and whether the caller authored it; never a staff subject and no visit value but the visit's
identifier (Q-E, Q-F A). A list is newest first (G-10 A), with no count and no paging. A visit,
customer or note outside the caller's scope is answered exactly as one that exists nowhere: 404
`not found`. Every response carries `Cache-Control: no-store`, set for all of `/api/` in
`main.py` (ADR-0005-C12).
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.api.auth import Problem
from app.api.customers import RequestModel
from app.api.dependencies import get_clock, get_database
from app.api.visits import visit_store
from app.auth.gate import AccessFirstRoute, current_caller
from app.core.clock import Clock
from app.data.database import Database
from app.data.notes import NoteStore
from app.data.visits import VisitStore
from app.domain import notes as rules
from app.domain.caller import Caller
from app.domain.notes import ShownNote
from app.services import notes as service

router = APIRouter(route_class=AccessFirstRoute)


class NoteIn(RequestModel):
    """A note's text, the whole body of a create and of an edit. Any other key is a 422 unknown
    field. Missing, `null`, empty, whitespace only, a character PostgreSQL cannot hold, or more
    than 10 000 characters once trimmed and in NFC is refused (G-3 A, G-9 A)."""

    text: Annotated[StrictStr, Field(max_length=rules.NOTE_TEXT_RAW_LIMIT)]

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        return rules.note_text(value)


# The largest note body whose text passes its raw cap: each code point of a value or a key at
# most 12 bytes (an astral character written as two `\uXXXX` escapes), plus the framing.
_ESCAPED_BYTES_PER_CODE_POINT = 12
_OBJECT_FRAMING = 256
LARGEST_NOTE_BODY = _OBJECT_FRAMING + _ESCAPED_BYTES_PER_CODE_POINT * (
    len("text") + rules.NOTE_TEXT_RAW_LIMIT
)


class NoteOut(BaseModel):
    """A note as one caller reads it. `visit_id` is `null` for a customer-level note.
    `by_manager` is the manager mark: true when the author held `manager` when writing it.
    `author_name` is the author's display name, `null` when there is none (G-8 A).
    `authored_by_caller` tells whether the caller wrote it, the only note it may edit."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    customer_id: UUID
    visit_id: UUID | None
    text: str
    created_at: AwareDatetime
    by_manager: bool
    author_name: str | None
    authored_by_caller: bool

    @classmethod
    def of(cls, shown: ShownNote) -> "NoteOut":
        note = shown.note
        return cls(
            id=note.id,
            customer_id=note.customer_id,
            visit_id=note.visit_id,
            text=note.text,
            created_at=note.created_at,
            by_manager=note.by_manager,
            author_name=note.author_name,
            authored_by_caller=shown.authored_by_caller,
        )


class NoteList(BaseModel):
    """Notes newest first by creation instant (an edit does not move a note), with no paging and
    no count."""

    model_config = ConfigDict(extra="forbid")

    items: list[NoteOut]

    @classmethod
    def of(cls, shown: list[ShownNote]) -> "NoteList":
        return cls(items=[NoteOut.of(note) for note in shown])


_REFUSALS: dict[int | str, dict[str, Any]] = {
    401: {"model": Problem},
    403: {"model": Problem},
    404: {"model": Problem},
    503: {"model": Problem},
}


def note_store(database: Annotated[Database, Depends(get_database)]) -> NoteStore:
    return NoteStore(database)


Store = Annotated[NoteStore, Depends(note_store)]
Visits = Annotated[VisitStore, Depends(visit_store)]
CurrentCaller = Annotated[Caller, Depends(current_caller)]
CurrentClock = Annotated[Clock, Depends(get_clock)]


@router.post(
    "/visits/{visit_id}/notes",
    operation_id="note_create_on_visit",
    status_code=201,
    response_model=NoteOut,
    # 403: no `rep`, or an all-records caller naming a visit it does not own; 404: not the
    # caller's own visit or none.
    responses=_REFUSALS,
)
def create_on_visit(
    visit_id: UUID,
    body: NoteIn,
    caller: CurrentCaller,
    store: Store,
    visits: Visits,
    clock: CurrentClock,
) -> NoteOut:
    return NoteOut.of(service.add_to_visit(store, visits, caller, visit_id, body.text, clock))


@router.get(
    "/visits/{visit_id}/notes",
    operation_id="note_list_of_visit",
    response_model=NoteList,
    responses=_REFUSALS,
)
def list_of_visit(visit_id: UUID, caller: CurrentCaller, store: Store) -> NoteList:
    """The notes of a visit the caller may read."""
    return NoteList.of(service.list_for_visit(store, caller, visit_id))


@router.post(
    "/customers/{customer_id}/notes",
    operation_id="note_create_on_customer",
    status_code=201,
    response_model=NoteOut,
    responses=_REFUSALS,
)
def create_on_customer(
    customer_id: UUID, body: NoteIn, caller: CurrentCaller, store: Store, clock: CurrentClock
) -> NoteOut:
    """A customer-level note: by a rep on its own customer, by a manager on any (NOT-2)."""
    return NoteOut.of(service.add_to_customer(store, caller, customer_id, body.text, clock))


@router.get(
    "/customers/{customer_id}/notes",
    operation_id="note_list_of_customer",
    response_model=NoteList,
    responses=_REFUSALS,
)
def list_of_customer(customer_id: UUID, caller: CurrentCaller, store: Store) -> NoteList:
    """Every note of a customer the caller may read: its visit notes and its customer notes."""
    return NoteList.of(service.list_for_customer(store, caller, customer_id))


@router.put(
    "/notes/{note_id}",
    operation_id="note_edit",
    response_model=NoteOut,
    # 403 `not permitted`: a note the caller can read but did not write (ADR-0003-C46).
    responses=_REFUSALS,
)
def edit_note(note_id: UUID, body: NoteIn, caller: CurrentCaller, store: Store) -> NoteOut:
    """The note's text; only its author may change it."""
    return NoteOut.of(service.edit_note(store, caller, note_id, body.text))
