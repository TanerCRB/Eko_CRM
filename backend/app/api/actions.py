"""Actions: create one from a note, read one, list the caller's, a note's or a customer's, read an
action's status history, change its status and edit it (EKO-4-04; ACT-1, ACT-2, ACT-3, ACC-4,
ACC-5, ACC-6, ACC-8, PRH-4, PRH-6; the EKO-4-04 addenda's ADR-0003-C47, C48, C49 and
ADR-0005-C26); and read the caller's reminders, its own due actions with their count (EKO-4-05;
ACT-4; the draft addendum's ADR-0003-C50).

The handlers pass the caller value inward and decide nothing about ownership. A create's body is
the note's identifier, the description and an optional due date; an edit's the description and the
due date. An owner, an author, a status, a mark, a time or Overdue is a 422 unknown field, so none
is ever a request value. The description has a raw cap checked before trimming and NFC, then is
stored trimmed and NFC, at most 1 000 characters; a due date is a Europe/Warsaw calendar date
written exactly `YYYY-MM-DD` (ADR-0001 Constraint 3), omitted or `null` for none. A refusal names
its field with a fixed reason and never repeats the value (ADR-0005 PD-C3). Path parameters are
UUIDs only (ADR-0005-C13); no description or name is ever in a URL.

An action answer carries its identifiers, description, due date, status, Overdue as of the
server's Europe/Warsaw "today", creation instant (UTC, with its offset), manager mark, its owner's
and author's display names, and whether the caller owns it and authored it; a status-change answer
its from- and to-status, instant, manager mark, changer's display name and whether the caller made
it. Neither carries a staff subject. A note, customer or action outside the caller's scope is
answered exactly as one that exists nowhere: 404 `not found`. A change the caller may not make on
an action it can read is 403 `not permitted`; a status change the glossary refuses from the stored
status is 409 `transition not allowed`. Every response carries `Cache-Control: no-store`, set for
all of `/api/` in `main.py` (ADR-0005-C12).
"""

from datetime import date as Date
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.api.auth import Problem
from app.api.customers import RequestModel
from app.api.dependencies import get_clock, get_database
from app.api.visits import CALENDAR_DAY, _calendar_date
from app.auth.gate import AccessFirstRoute, current_caller
from app.core.clock import Clock
from app.data.actions import ActionStore
from app.data.database import Database
from app.domain import actions as rules
from app.domain.actions import ActionStatus, ActionText, ShownAction, ShownChange
from app.domain.caller import Caller
from app.services import actions as service

router = APIRouter(route_class=AccessFirstRoute)

Status = Literal["to_do", "in_progress", "done", "cancelled"]
TRANSITION_REFUSED = "transition not allowed"


class ActionEdit(RequestModel):
    """An action's description and due date, the whole body of an edit (G-2 A). Any other key is
    a 422 unknown field. The description is required: missing, `null`, empty, whitespace only, a
    character PostgreSQL cannot hold, or more than 1 000 characters once trimmed and in NFC is
    refused (G-10 A). The due date, omitted or `null`, is none."""

    description: Annotated[StrictStr, Field(max_length=rules.ACTION_DESCRIPTION_RAW_LIMIT)]
    # Exactly `YYYY-MM-DD`: a string judged after JSON decoding, never an instant or a timestamp.
    due_date: (
        Annotated[
            StrictStr,
            Field(max_length=10, pattern=CALENDAR_DAY, json_schema_extra={"format": "date"}),
        ]
        | None
    ) = None

    @field_validator("description")
    @classmethod
    def _description(cls, value: str) -> str:
        return rules.action_description(value)

    @field_validator("due_date")
    @classmethod
    def _due_date(cls, value: str | None) -> str | None:
        if value is not None:
            _calendar_date(value)
        return value

    @property
    def due_day(self) -> Date | None:
        return None if self.due_date is None else Date.fromisoformat(self.due_date)

    def text(self) -> ActionText:
        return ActionText(self.description, self.due_day)


class ActionCreate(ActionEdit):
    """A new action: the note it is created from, its description and its due date (ACT-1). Its
    owner, author, status, mark, creation instant and Overdue are never part of the request."""

    note_id: UUID


class ActionStatusIn(RequestModel):
    """The status an action is moved to; any other key, Overdue included, is a 422 unknown
    field."""

    status: Status


# The largest action body whose fields pass their raw caps: each code point of a value or a key at
# most 12 bytes (an astral character written as two `\uXXXX` escapes), plus the framing. The
# identifier is counted at its longest accepted form.
_ESCAPED_BYTES_PER_CODE_POINT = 12
_OBJECT_FRAMING = 256
_KEYS = ("note_id", "description", "due_date")
_UUID_TEXT = len("urn:uuid:") + 36
LARGEST_ACTION_BODY = _OBJECT_FRAMING + _ESCAPED_BYTES_PER_CODE_POINT * (
    sum(len(key) for key in _KEYS)
    + rules.ACTION_DESCRIPTION_RAW_LIMIT
    + _UUID_TEXT
    + len("2026-12-01")
)


class ActionOut(BaseModel):
    """An action as one caller reads it at one moment. `due_date` is a Europe/Warsaw calendar
    date, `null` when none. `overdue` is computed by the server when the action is read: true only
    when the due day has passed in Warsaw and the status is neither `done` nor `cancelled`.
    `by_manager` is the manager mark: true when the creator held `manager`. `owner_name` and
    `author_name` are display names, `null` when there is none; `owned_by_caller` and
    `authored_by_caller` tell the caller's relation to it."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    note_id: UUID
    customer_id: UUID
    description: str
    due_date: Date | None
    status: Status
    overdue: bool
    created_at: AwareDatetime
    by_manager: bool
    owner_name: str | None
    author_name: str | None
    owned_by_caller: bool
    authored_by_caller: bool

    @classmethod
    def of(cls, shown: ShownAction) -> "ActionOut":
        action = shown.action
        return cls(
            id=action.id,
            note_id=action.note_id,
            customer_id=action.customer_id,
            description=action.description,
            due_date=action.due_date,
            status=action.status.value,
            overdue=shown.overdue,
            created_at=action.created_at,
            by_manager=action.by_manager,
            owner_name=action.owner_name,
            author_name=action.author_name,
            owned_by_caller=shown.owned_by_caller,
            authored_by_caller=shown.authored_by_caller,
        )


class ActionList(BaseModel):
    """Actions with no paging and no count; the order is not part of the contract (D-1)."""

    model_config = ConfigDict(extra="forbid")

    items: list[ActionOut]

    @classmethod
    def of(cls, shown: list[ShownAction]) -> "ActionList":
        return cls(items=[ActionOut.of(action) for action in shown])


class ActionReminders(BaseModel):
    """The caller's reminders (ACT-4): the actions it owns or authored that are `to_do` or
    `in_progress` with a due day of today or earlier in Warsaw, earliest due day first, then the
    oldest created. `count` is the number of `items`; there is no paging."""

    model_config = ConfigDict(extra="forbid")

    count: int
    items: list[ActionOut]

    @classmethod
    def of(cls, shown: list[ShownAction]) -> "ActionReminders":
        items = [ActionOut.of(action) for action in shown]
        return cls(count=len(items), items=items)


class ActionStatusChangeOut(BaseModel):
    """One accepted status change. `by_manager` is true when the changer held `manager`;
    `changer_name` is a display name, `null` when there is none; `changed_by_caller` tells whether
    the caller made it."""

    model_config = ConfigDict(extra="forbid")

    from_status: Status
    to_status: Status
    changed_at: AwareDatetime
    by_manager: bool
    changer_name: str | None
    changed_by_caller: bool

    @classmethod
    def of(cls, shown: ShownChange) -> "ActionStatusChangeOut":
        change = shown.change
        return cls(
            from_status=change.from_status.value,
            to_status=change.to_status.value,
            changed_at=change.changed_at,
            by_manager=change.by_manager,
            changer_name=change.changer_name,
            changed_by_caller=shown.changed_by_caller,
        )


class ActionHistory(BaseModel):
    """An action's status changes, oldest first in the order they were recorded; none for an
    action whose status never changed (G-11 A)."""

    model_config = ConfigDict(extra="forbid")

    items: list[ActionStatusChangeOut]

    @classmethod
    def of(cls, shown: list[ShownChange]) -> "ActionHistory":
        return cls(items=[ActionStatusChangeOut.of(change) for change in shown])


_REFUSALS: dict[int | str, dict[str, Any]] = {
    401: {"model": Problem},
    403: {"model": Problem},
    404: {"model": Problem},
    503: {"model": Problem},
}


def action_store(database: Annotated[Database, Depends(get_database)]) -> ActionStore:
    return ActionStore(database)


Store = Annotated[ActionStore, Depends(action_store)]
CurrentCaller = Annotated[Caller, Depends(current_caller)]
CurrentClock = Annotated[Clock, Depends(get_clock)]


@router.post(
    "/actions",
    operation_id="action_create",
    status_code=201,
    response_model=ActionOut,
    # 404: the note is outside the caller's note scope or exists nowhere; 403 `not permitted`: a
    # note the caller can read but did not write (ADR-0003-C47).
    responses=_REFUSALS,
)
def create_action(
    body: ActionCreate, caller: CurrentCaller, store: Store, clock: CurrentClock
) -> ActionOut:
    return ActionOut.of(service.create_action(store, caller, body.note_id, body.text(), clock))


@router.get("/actions", operation_id="action_list", response_model=ActionList, responses=_REFUSALS)
def list_actions(caller: CurrentCaller, store: Store, clock: CurrentClock) -> ActionList:
    """Every action the caller may read: the Follow-ups list (G-12 A)."""
    return ActionList.of(service.list_actions(store, caller, clock))


@router.get(
    "/reminders",
    operation_id="action_reminders",
    response_model=ActionReminders,
    responses={status: _REFUSALS[status] for status in (401, 403, 503)},
)
def read_reminders(caller: CurrentCaller, store: Store, clock: CurrentClock) -> ActionReminders:
    """The caller's own due actions and their count, computed at this read (ACT-3, ACT-4)."""
    return ActionReminders.of(service.due_actions(store, caller, clock))


@router.get(
    "/actions/{action_id}",
    operation_id="action_read",
    response_model=ActionOut,
    responses=_REFUSALS,
)
def read_action(
    action_id: UUID, caller: CurrentCaller, store: Store, clock: CurrentClock
) -> ActionOut:
    return ActionOut.of(service.read_action(store, caller, action_id, clock))


@router.put(
    "/actions/{action_id}",
    operation_id="action_edit",
    response_model=ActionOut,
    # 403 `not permitted`: an action the caller can read but does not both own and author.
    responses=_REFUSALS,
)
def edit_action(
    action_id: UUID, body: ActionEdit, caller: CurrentCaller, store: Store, clock: CurrentClock
) -> ActionOut:
    """The description and the due date; only a caller that owns and authored the action."""
    return ActionOut.of(service.edit_action(store, caller, action_id, body.text(), clock))


@router.post(
    "/actions/{action_id}/status",
    operation_id="action_change_status",
    response_model=ActionOut,
    # 403 `not permitted`: a target the caller may not set on an action it can read; 409
    # `transition not allowed`: the glossary refuses the change from the stored status.
    responses={**_REFUSALS, 409: {"model": Problem}},
)
def change_status(
    action_id: UUID,
    body: ActionStatusIn,
    caller: CurrentCaller,
    store: Store,
    clock: CurrentClock,
) -> ActionOut:
    target = ActionStatus(body.status)
    return ActionOut.of(service.change_status(store, caller, action_id, target, clock))


@router.get(
    "/actions/{action_id}/history",
    operation_id="action_history",
    response_model=ActionHistory,
    responses=_REFUSALS,
)
def read_history(action_id: UUID, caller: CurrentCaller, store: Store) -> ActionHistory:
    return ActionHistory.of(service.history(store, caller, action_id))


@router.get(
    "/notes/{note_id}/actions",
    operation_id="action_list_of_note",
    response_model=ActionList,
    responses=_REFUSALS,
)
def list_of_note(
    note_id: UUID, caller: CurrentCaller, store: Store, clock: CurrentClock
) -> ActionList:
    """The actions created from a note the caller may read: the note view's list."""
    return ActionList.of(service.list_for_note(store, caller, note_id, clock))


@router.get(
    "/customers/{customer_id}/actions",
    operation_id="action_list_of_customer",
    response_model=ActionList,
    responses=_REFUSALS,
)
def list_of_customer(
    customer_id: UUID, caller: CurrentCaller, store: Store, clock: CurrentClock
) -> ActionList:
    """Every action of a customer the caller may read."""
    return ActionList.of(service.list_for_customer(store, caller, customer_id, clock))
