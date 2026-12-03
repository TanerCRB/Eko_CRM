"""Actions as the brief defines them (ACT-1, ACT-2, ACT-3; glossary *Action*, *Action statuses*,
*Overdue*) and the rules gate 1 of EKO-4-04 fixed (D-1: G-1 to G-12 A, Q-A to Q-F A; the EKO-4-04
addenda's ADR-0003-C47, C48, C49 and ADR-0005-C26).

An action comes from exactly one note and belongs to that note's customer. Its owner, author,
creation instant and manager mark are facts of the moment it was created and never change; an edit
changes its description and due date only, a status change its status only. The description is
trimmed at both ends and stored as Unicode NFC, its inside kept as sent; it is never interpreted
as markup. The due date is a Europe/Warsaw calendar date with no time of day. Overdue is never
stored: it is computed from the due date, the status and "today" whenever an action is read. A
rule that refuses a value raises `ValueError` with a fixed message that never repeats the value
(ADR-0005 PD-C3).
"""

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, StrEnum
from uuid import UUID

from app.domain.caller import Caller
from app.domain.customers import NFC_COMPOSITION_LIMIT, stored_text

# G-10 A: counted on the trimmed NFC form.
ACTION_DESCRIPTION_LIMIT = 1_000
# Checked on the description as sent, before trimming and NFC (the ADR-0003 gate-2 rule).
ACTION_DESCRIPTION_RAW_LIMIT = NFC_COMPOSITION_LIMIT * ACTION_DESCRIPTION_LIMIT


class ActionStatus(StrEnum):
    """The glossary's four statuses, as stored and as answered."""

    TO_DO = "to_do"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"


# The statuses a manager that does not own an action may set (ACC-5, G-4 A).
CLOSING = frozenset({ActionStatus.DONE, ActionStatus.CANCELLED})
# The statuses an action is still open in, the complement of `CLOSING`: only these can be due
# (ACT-4), as only these can be Overdue.
OPEN = frozenset(ActionStatus) - CLOSING

# The glossary's transitions (ACT-2), as the statuses each target may be reached from. A change to
# the same status is no transition.
_SOURCES: dict[ActionStatus, frozenset[ActionStatus]] = {
    ActionStatus.TO_DO: frozenset(
        {ActionStatus.IN_PROGRESS, ActionStatus.DONE, ActionStatus.CANCELLED}
    ),
    ActionStatus.IN_PROGRESS: frozenset({ActionStatus.TO_DO}),
    ActionStatus.DONE: frozenset({ActionStatus.TO_DO, ActionStatus.IN_PROGRESS}),
    ActionStatus.CANCELLED: frozenset({ActionStatus.TO_DO, ActionStatus.IN_PROGRESS}),
}


def sources_of(target: ActionStatus) -> frozenset[ActionStatus]:
    """The stored statuses `target` may be reached from; judged by the statement that writes the
    status, against the status it finds (G-8 A)."""
    return _SOURCES[target]


class ActionNotFound(Exception):
    """No action with this identifier is inside the caller's action scope: missing and not visible
    are the same answer (ADR-0003-C47)."""


class TransitionRefused(Exception):
    """The glossary does not allow the change from the stored status, the same status included
    (ADR-0003-C48): HTTP 409 with a fixed detail naming no value."""


class NotWritten(Enum):
    """Why a scoped action write wrote nothing once its body passed, asked under the same scope:
    the record is outside it or exists nowhere; it is inside it and the caller may not make this
    write; or, for a status change, the glossary refuses it from the stored status."""

    MISSING = "missing"
    NOT_PERMITTED = "not permitted"
    TRANSITION = "transition"


def action_description(raw: str) -> str:
    """Trimmed, then NFC; required and at most `ACTION_DESCRIPTION_LIMIT` characters (G-10 A)."""
    description = stored_text(raw.strip())
    if not description:
        raise ValueError("a description is required")
    if len(description) > ACTION_DESCRIPTION_LIMIT:
        raise ValueError(f"at most {ACTION_DESCRIPTION_LIMIT} characters")
    return description


def is_overdue(due_date: date | None, status: ActionStatus, today: date) -> bool:
    """True only when the due day has passed in Europe/Warsaw terms and the action is neither Done
    nor Cancelled: due today is not Overdue, and no due date never is (ACT-3)."""
    if due_date is None or status in CLOSING:
        return False
    return due_date < today


def _aware(instant: datetime) -> None:
    if instant.utcoffset() is None:
        raise ValueError("an instant needs its offset")


@dataclass(frozen=True)
class ActionDraft:
    """An action as a create writes it: its description and due date, and the facts of the moment
    of writing taken from the verified caller and the injected clock, never from the request."""

    description: str
    due_date: date | None
    by_manager: bool
    created_at: datetime

    def __post_init__(self) -> None:
        _aware(self.created_at)


@dataclass(frozen=True)
class ActionText:
    """What an edit writes: the description and the due date, nothing else (G-2 A)."""

    description: str
    due_date: date | None


@dataclass(frozen=True)
class StatusChangeDraft:
    """A status change as it is recorded: the target status, the changer's manager mark taken from
    the verified caller and the instant from the injected clock."""

    target: ActionStatus
    by_manager: bool
    changed_at: datetime

    def __post_init__(self) -> None:
        _aware(self.changed_at)


@dataclass(frozen=True)
class Action:
    """An action as stored, with its owner's and author's display names as the copy holds them, or
    none (ADR-0005-C26)."""

    id: UUID
    note_id: UUID
    customer_id: UUID
    owner_subject: str
    author_subject: str
    description: str
    due_date: date | None
    status: ActionStatus
    by_manager: bool
    created_at: datetime
    owner_name: str | None
    author_name: str | None


@dataclass(frozen=True)
class StatusChange:
    """One recorded status change, with its changer's display name as the copy holds it, or none."""

    from_status: ActionStatus
    to_status: ActionStatus
    changer_subject: str
    by_manager: bool
    changed_at: datetime
    changer_name: str | None


@dataclass(frozen=True)
class ShownAction:
    """An action as answered to one caller at one moment: Overdue as of that caller's "today", and
    whether that caller owns it and authored it; never a subject (ADR-0005-C26)."""

    action: Action
    overdue: bool
    owned_by_caller: bool
    authored_by_caller: bool


@dataclass(frozen=True)
class ShownChange:
    """A status change as answered to one caller: whether that caller made it; never a subject."""

    change: StatusChange
    changed_by_caller: bool


def shown(action: Action, caller: Caller, today: date) -> ShownAction:
    return ShownAction(
        action,
        is_overdue(action.due_date, action.status, today),
        action.owner_subject == caller.subject,
        action.author_subject == caller.subject,
    )


def shown_change(change: StatusChange, caller: Caller) -> ShownChange:
    return ShownChange(change, change.changer_subject == caller.subject)
