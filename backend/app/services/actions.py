"""Action use cases (EKO-4-04): create an action from a note, read one, list the caller's actions,
a note's or a customer's, read an action's status history, change its status and edit it; and the
caller's reminders (EKO-4-05).

Each receives the caller value and takes its scope and its owner, changer and editor conditions
only from `app.domain.ownership`, so the rules are decided there and applied by
`app.data.actions`; nothing here compares an owner or an author (ADR-0003-C47, C48, C49). The
author is the caller's subject, the marks are decided from the caller value, and the creation and
change instants and "today" come from the injected clock, read once per operation (ADR-0002-C13,
C14); none is ever a request value.

A create answers in the order C47 fixes, after the body was judged: the note under the note scope
(404), a note in that scope the caller did not write (403). A status change: the action under the
action scope (404), a target the caller may not set on it (403), a transition the glossary refuses
from the stored status (409). An edit: the action under the action scope (404), an action the
caller does not both own and author (403).
"""

from datetime import date
from uuid import UUID

from app.core.clock import Clock
from app.data.actions import ActionStore
from app.domain.actions import (
    Action,
    ActionDraft,
    ActionNotFound,
    ActionStatus,
    ActionText,
    NotWritten,
    ShownAction,
    ShownChange,
    StatusChangeDraft,
    TransitionRefused,
    shown,
    shown_change,
    sources_of,
)
from app.domain.caller import Caller
from app.domain.customers import CustomerNotFound
from app.domain.notes import NoteNotFound, manager_mark
from app.domain.ownership import (
    NotPermitted,
    action_editor,
    action_owner,
    action_scope,
    note_authorship,
    note_scope,
    reminder_selection,
    status_changer,
)
from app.domain.warsaw import today_of


def _today(clock: Clock) -> date:
    return today_of(clock.now())


def _written(result: Action | NotWritten, missing: type[Exception]) -> Action:
    if result is NotWritten.MISSING:
        raise missing
    if result is NotWritten.NOT_PERMITTED:
        raise NotPermitted
    if result is NotWritten.TRANSITION:
        raise TransitionRefused
    return result


def create_action(
    store: ActionStore,
    caller: Caller,
    note_id: UUID,
    text: ActionText,
    clock: Clock,
) -> ShownAction:
    """An action from a note the caller wrote and can see; status To do (ACT-1)."""
    now = clock.now()
    draft = ActionDraft(text.description, text.due_date, manager_mark(caller), now)
    written = store.create(
        note_scope(caller), note_authorship(caller), action_owner(caller), note_id, draft
    )
    return shown(_written(written, NoteNotFound), caller, today_of(now))


def read_action(store: ActionStore, caller: Caller, action_id: UUID, clock: Clock) -> ShownAction:
    found = store.find(action_scope(caller), action_id)
    if found is None:
        raise ActionNotFound
    return shown(found, caller, _today(clock))


def list_actions(store: ActionStore, caller: Caller, clock: Clock) -> list[ShownAction]:
    """Every action the caller may read: a rep's customers', a manager's all (G-12 A)."""
    today = _today(clock)
    return [shown(action, caller, today) for action in store.find_all(action_scope(caller))]


def due_actions(store: ActionStore, caller: Caller, clock: Clock) -> list[ShownAction]:
    """The caller's reminders: its own open actions due today or earlier, inside its action scope
    (ACT-4, G-1 A). One "today" decides both which actions are due and each one's Overdue."""
    scope = action_scope(caller)
    today = _today(clock)
    found = store.find_due(scope, reminder_selection(caller), today)
    return [shown(action, caller, today) for action in found]


def list_for_note(
    store: ActionStore, caller: Caller, note_id: UUID, clock: Clock
) -> list[ShownAction]:
    found = store.find_for_note(action_scope(caller), note_id)
    if found is None:
        raise NoteNotFound
    today = _today(clock)
    return [shown(action, caller, today) for action in found]


def list_for_customer(
    store: ActionStore, caller: Caller, customer_id: UUID, clock: Clock
) -> list[ShownAction]:
    found = store.find_for_customer(action_scope(caller), customer_id)
    if found is None:
        raise CustomerNotFound
    today = _today(clock)
    return [shown(action, caller, today) for action in found]


def history(store: ActionStore, caller: Caller, action_id: UUID) -> list[ShownChange]:
    found = store.history(action_scope(caller), action_id)
    if found is None:
        raise ActionNotFound
    return [shown_change(change, caller) for change in found]


def change_status(
    store: ActionStore,
    caller: Caller,
    action_id: UUID,
    target: ActionStatus,
    clock: Clock,
) -> ShownAction:
    """The action's status, judged against the stored one in the writing statement (G-8 A); each
    accepted change records who made it and when (ACT-2)."""
    now = clock.now()
    draft = StatusChangeDraft(target, manager_mark(caller), now)
    result = store.change_status(
        action_scope(caller), status_changer(caller, target), action_id, sources_of(target), draft
    )
    return shown(_written(result, ActionNotFound), caller, today_of(now))


def edit_action(
    store: ActionStore, caller: Caller, action_id: UUID, text: ActionText, clock: Clock
) -> ShownAction:
    """The action's description and due date only; its status, owner, author, note, mark and
    creation instant stay as written (G-2 A)."""
    result = store.edit(action_scope(caller), action_editor(caller), action_id, text)
    return shown(_written(result, ActionNotFound), caller, _today(clock))
