"""Actions and their status changes in PostgreSQL: the only module that reads or writes the action
and status-change tables (ADR-0003-C35; the EKO-4-04 addendum's ADR-0003-C47, C48 and C49).

Every function here takes a scope as a required argument and applies it in the statement that
selects or writes the rows. An action's scope owner is its customer's owner, so the action scope
compares `customer.owner_subject` of the action's customer, joined in the same statement; never the
action's own `owner_subject`, its author or its note's author. A status change is reached only
through its action, under the same scope. An action outside the scope is never loaded, so "not
visible" and "missing" are the same.

A create inserts from the note row that the note scope and the authorship condition select, in
one statement: the action's customer is that note's `customer_id`, and its owner, when the caller
holds `manager`, that customer's `owner_subject`, both read by the inserting statement. A status
change's `UPDATE` carries the scope, the owner condition and the glossary's allowed stored statuses
together, so the transition is judged against the status the writing statement finds (G-8 A);
`RETURNING old.status` (PostgreSQL 18) gives the status it replaced. An edit's `UPDATE` carries the
scope and the owner-and-author condition. Only when a write wrote nothing is the reason asked, under
the same scope. Every write is read back under its scope before the commit, so a write that cannot
be read back is rolled back (the EKO-4-08 pattern).

A create, a status change and an edit first lock their customer's row `FOR KEY SHARE`, so a
reassignment holding it `FOR UPDATE` makes them wait, and their scoped statement, started after the
lock is granted, judges the committed owner (the creates clause of the EKO-3-07 addendum;
ADR-0003-C54). The lock is their first, in the order of ADR-0003-C51.

The one write that selects actions by their customer is the cancellation an archive makes
(EKO-4-06, ADR-0003-C51): statements that commit nothing, run in the archive's transaction by
`app.data.customers`, under the action scope without C48's owner condition.

The display names are read from the copy in the action's own statement, so they reach only a caller
whose scope holds the action (ADR-0005-C26); the copy's role item is never read. Identifiers are
UUIDv4 values generated here (ADR-0006); instants arrive from the service's injected clock. Nothing
here logs a value of a row.
"""

import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    BindParameter,
    Boolean,
    ColumnElement,
    Connection,
    Date,
    DateTime,
    Exists,
    Row,
    Select,
    Text,
    Uuid,
    exists,
    func,
    insert,
    literal,
    literal_column,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import InstrumentedAttribute, aliased

from app.data.database import Database
from app.data.models import (
    ActionRow,
    ActionStatusChangeRow,
    CustomerRow,
    NoteRow,
    StaffDisplayNameRow,
)
from app.data.notes import note_visible
from app.data.sessions import StorageUnavailable
from app.domain.actions import (
    OPEN,
    Action,
    ActionDraft,
    ActionStatus,
    ActionText,
    NotWritten,
    StatusChange,
    StatusChangeDraft,
    sources_of,
)
from app.domain.customers import Archiver
from app.domain.ownership import (
    ActionEditor,
    ActionOwner,
    AllRecords,
    AuthoredBy,
    OwnedOrAuthored,
    StatusChanger,
    VisibilityScope,
)

logger = logging.getLogger(__name__)

_Owner = aliased(StaffDisplayNameRow)
_Author = aliased(StaffDisplayNameRow)
_Changer = aliased(StaffDisplayNameRow)


def new_identifier() -> uuid.UUID:
    """A random (version 4) identifier: no state a restore could rewind."""
    return uuid.uuid4()


def _customer_visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The customer scope, on the customer's own owner: the action scope, by join (C47)."""
    if isinstance(scope, AllRecords):
        return true()
    return CustomerRow.owner_subject == scope.subject


def _in_scope(scope: VisibilityScope) -> Exists:
    """The action scope, correlated to the action row a write selects."""
    return exists().where(CustomerRow.id == ActionRow.customer_id, _customer_visible(scope))


def _shown(scope: VisibilityScope) -> Select[Any]:
    """Actions with their owner's and author's names, in one statement under the action scope."""
    return (
        select(
            ActionRow.id,
            ActionRow.note_id,
            ActionRow.customer_id,
            ActionRow.owner_subject,
            ActionRow.author_subject,
            ActionRow.description,
            ActionRow.due_date,
            ActionRow.status,
            ActionRow.by_manager,
            ActionRow.created_at,
            _Owner.display_name,
            _Author.display_name,
        )
        .join(CustomerRow, CustomerRow.id == ActionRow.customer_id)
        .outerjoin(_Owner, _Owner.subject == ActionRow.owner_subject)
        .outerjoin(_Author, _Author.subject == ActionRow.author_subject)
        .where(_customer_visible(scope))
    )


def _listed(scope: VisibilityScope, parent: ColumnElement[bool]) -> Select[Any]:
    """The actions of one parent under the action scope, oldest first by creation instant, the
    identifier breaking ties so the answer is stable (no order is part of the contract, D-1)."""
    return _shown(scope).where(parent).order_by(ActionRow.created_at, ActionRow.id)


def _action(row: Row[Any]) -> Action:
    (
        action_id,
        note_id,
        customer_id,
        owner,
        author,
        description,
        due_date,
        status,
        by_manager,
        created_at,
        owner_name,
        author_name,
    ) = row
    return Action(
        id=action_id,
        note_id=note_id,
        customer_id=customer_id,
        owner_subject=owner,
        author_subject=author,
        description=description,
        due_date=due_date,
        status=ActionStatus(status),
        by_manager=by_manager,
        created_at=created_at.astimezone(UTC),
        owner_name=owner_name,
        author_name=author_name,
    )


def _find(connection: Connection, scope: VisibilityScope, action_id: uuid.UUID) -> Action | None:
    row = connection.execute(_shown(scope).where(ActionRow.id == action_id)).first()
    return None if row is None else _action(row)


def _visible(connection: Connection, scope: VisibilityScope, action_id: uuid.UUID) -> bool:
    found = connection.execute(
        select(ActionRow.id).where(ActionRow.id == action_id, _in_scope(scope))
    ).first()
    return found is not None


def _read_back(connection: Connection, scope: VisibilityScope, action_id: uuid.UUID) -> Action:
    found = _find(connection, scope, action_id)
    if found is None:
        # The row this transaction wrote, read back under the same scope; raised before the
        # commit, so leaving the block rolls the write back.
        raise RuntimeError("a written action could not be read back")
    return found


def cancel_on_archive(
    connection: Connection,
    scope: VisibilityScope,
    customer_id: uuid.UUID,
    archiver: Archiver,
    at: datetime,
) -> None:
    """In the open transaction of the archive that moved `customer_id` from active to archived,
    every action of that customer in a status Cancelled may be reached from (To do, In progress)
    set to Cancelled by one `UPDATE`, whoever owns the action, so the status is judged against the
    one that statement finds (G-8 A); then, for each, one status change from the status it
    replaced, by the archiving caller, at `at`. Nothing is committed here (ADR-0003-C51, Q-C A).
    The customer is selected under the archive's own scope in the same statement, never under the
    owner condition of C48. Each history row is inserted under the lock that `UPDATE` took on its
    action, so its next position cannot be taken by a concurrent change."""
    if at.utcoffset() is None:
        raise ValueError("an instant needs its offset")
    target = ActionStatus.CANCELLED
    replaced: Sequence[Row[Any]] = connection.execute(
        update(ActionRow)
        .where(
            ActionRow.customer_id == customer_id,
            ActionRow.status.in_(sorted(s.value for s in sources_of(target))),
            _in_scope(scope),
        )
        .values(status=target.value)
        .returning(ActionRow.id, literal_column("old.status"))
    ).all()
    for action_id, from_status in sorted(replaced):
        next_position = (
            select(func.coalesce(func.max(ActionStatusChangeRow.position), 0) + 1)
            .where(ActionStatusChangeRow.action_id == action_id)
            .scalar_subquery()
        )
        connection.execute(
            insert(ActionStatusChangeRow).values(
                id=new_identifier(),
                action_id=action_id,
                position=next_position,
                from_status=from_status,
                to_status=target.value,
                changer_subject=archiver.subject,
                by_manager=archiver.by_manager,
                changed_at=at,
            )
        )


class ActionStore:
    def __init__(self, database: Database) -> None:
        self._engine = database.engine

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters, here a description.
            logger.warning("action storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    def create(
        self,
        scope: VisibilityScope,
        author: AuthoredBy,
        owner: ActionOwner,
        note_id: uuid.UUID,
        draft: ActionDraft,
    ) -> Action | NotWritten:
        """An action from the note the note scope and the authorship condition select, inserted
        by one statement that reads the note's customer and, when the owner is the customer's
        (`owner.of_customer`), that customer's `owner_subject`. `MISSING` when the scope selects
        no such note, `NOT_PERMITTED` when it does and the caller did not write it; either stores
        nothing. No customer or visit state
        refuses a create (G-5 A), and no status change is written (G-11 A).

        The note's customer row is locked `FOR KEY SHARE`, whoever owns it, before the inserting
        statement runs, and that statement, a new one, judges the scope and reads the owner after
        the lock is held: a reassignment holding the customer `FOR UPDATE` makes the lock wait,
        and the insert then sees what it committed (Reviewer R-02 of EKO-3-07). The read-back
        before the commit stays a guard of its own."""
        action_id = new_identifier()
        owner_value: InstrumentedAttribute[str] | BindParameter[str] = (
            CustomerRow.owner_subject
            if owner.of_customer
            else literal(owner.subject, Text(collation="C"))
        )
        selected = (
            select(
                literal(action_id, Uuid()),
                NoteRow.id,
                NoteRow.customer_id,
                owner_value,
                literal(author.subject, Text(collation="C")),
                literal(draft.description, Text()),
                literal(draft.due_date, Date()),
                literal(ActionStatus.TO_DO.value, Text(collation="C")),
                literal(draft.by_manager, Boolean()),
                literal(draft.created_at, DateTime(timezone=True)),
            )
            .select_from(NoteRow)
            .join(CustomerRow, CustomerRow.id == NoteRow.customer_id)
            .where(
                NoteRow.id == note_id,
                NoteRow.author_subject == author.subject,
                _customer_visible(scope),
            )
        )
        columns = [
            ActionRow.id,
            ActionRow.note_id,
            ActionRow.customer_id,
            ActionRow.owner_subject,
            ActionRow.author_subject,
            ActionRow.description,
            ActionRow.due_date,
            ActionRow.status,
            ActionRow.by_manager,
            ActionRow.created_at,
        ]
        with self._connection() as connection:
            seen = connection.execute(
                select(NoteRow.customer_id).where(NoteRow.id == note_id)
            ).scalar_one_or_none()
            if seen is not None:
                connection.execute(
                    select(CustomerRow.id)
                    .where(CustomerRow.id == seen)
                    .with_for_update(read=True, key_share=True)
                )
            written = connection.execute(
                insert(ActionRow).from_select(columns, selected).returning(ActionRow.id)
            ).scalar_one_or_none()
            if written is None:
                # Asked under the note scope: a note outside it is missing whoever wrote it; one the
                # caller reads only as its author on its own visit is not permitted (G-10 A).
                visible = connection.execute(
                    select(NoteRow.id)
                    .join(CustomerRow, CustomerRow.id == NoteRow.customer_id)
                    .where(NoteRow.id == note_id, note_visible(scope))
                ).first()
                return NotWritten.MISSING if visible is None else NotWritten.NOT_PERMITTED
            found = _read_back(connection, scope, written)
            connection.commit()
        return found

    def find(self, scope: VisibilityScope, action_id: uuid.UUID) -> Action | None:
        """The action by identifier and scope."""
        with self._connection() as connection:
            return _find(connection, scope, action_id)

    def find_all(self, scope: VisibilityScope) -> list[Action]:
        """Every action in the scope: a rep's customers' actions, or every action (G-12 A)."""
        with self._connection() as connection:
            return [_action(row) for row in connection.execute(_listed(scope, true())).all()]

    def find_due(
        self, scope: VisibilityScope, selection: OwnedOrAuthored, today: date
    ) -> list[Action]:
        """The reminders (ACT-4, G-1 A, G-5 A): in one statement under the action scope, the
        actions the selection's subject owns or authored, in an open status, with a due day set
        and not after `today`, a bind value. Earliest due day first, then the oldest creation
        instant, the identifier breaking ties so the answer is stable."""
        statement = (
            _shown(scope)
            .where(
                or_(
                    ActionRow.owner_subject == selection.subject,
                    ActionRow.author_subject == selection.subject,
                ),
                ActionRow.status.in_(sorted(s.value for s in OPEN)),
                ActionRow.due_date.is_not(None),
                ActionRow.due_date <= today,
            )
            .order_by(ActionRow.due_date, ActionRow.created_at, ActionRow.id)
        )
        with self._connection() as connection:
            return [_action(row) for row in connection.execute(statement).all()]

    def find_for_note(self, scope: VisibilityScope, note_id: uuid.UUID) -> list[Action] | None:
        """The actions created from a note the scope may read; `None` when the note is not
        readable."""
        with self._connection() as connection:
            visible = connection.execute(
                select(NoteRow.id)
                .join(CustomerRow, CustomerRow.id == NoteRow.customer_id)
                .where(NoteRow.id == note_id, _customer_visible(scope))
            ).first()
            if visible is None:
                return None
            statement = _listed(scope, ActionRow.note_id == note_id)
            return [_action(row) for row in connection.execute(statement).all()]

    def find_for_customer(
        self, scope: VisibilityScope, customer_id: uuid.UUID
    ) -> list[Action] | None:
        """Every action of a customer the scope may read; `None` when the customer is not
        readable."""
        with self._connection() as connection:
            visible = connection.execute(
                select(CustomerRow.id).where(
                    CustomerRow.id == customer_id, _customer_visible(scope)
                )
            ).first()
            if visible is None:
                return None
            statement = _listed(scope, ActionRow.customer_id == customer_id)
            return [_action(row) for row in connection.execute(statement).all()]

    def history(self, scope: VisibilityScope, action_id: uuid.UUID) -> list[StatusChange] | None:
        """The status changes of an action the scope may read, oldest first in the order they
        were recorded, with each changer's name; `None` when the action is not readable."""
        statement = (
            select(
                ActionStatusChangeRow.from_status,
                ActionStatusChangeRow.to_status,
                ActionStatusChangeRow.changer_subject,
                ActionStatusChangeRow.by_manager,
                ActionStatusChangeRow.changed_at,
                _Changer.display_name,
            )
            .join(ActionRow, ActionRow.id == ActionStatusChangeRow.action_id)
            .join(CustomerRow, CustomerRow.id == ActionRow.customer_id)
            .outerjoin(_Changer, _Changer.subject == ActionStatusChangeRow.changer_subject)
            .where(ActionStatusChangeRow.action_id == action_id, _customer_visible(scope))
            .order_by(ActionStatusChangeRow.position)
        )
        with self._connection() as connection:
            if not _visible(connection, scope, action_id):
                return None
            return [
                StatusChange(
                    from_status=ActionStatus(from_status),
                    to_status=ActionStatus(to_status),
                    changer_subject=changer,
                    by_manager=by_manager,
                    changed_at=changed_at.astimezone(UTC),
                    changer_name=name,
                )
                for from_status, to_status, changer, by_manager, changed_at, name in (
                    connection.execute(statement).all()
                )
            ]

    def change_status(
        self,
        scope: VisibilityScope,
        changer: StatusChanger,
        action_id: uuid.UUID,
        sources: frozenset[ActionStatus],
        draft: StatusChangeDraft,
    ) -> Action | NotWritten:
        """The action's status set to the draft's target by one `UPDATE` that selects the action
        by identifier under the action scope, the changer's owner condition and the stored
        statuses the target may be reached from, all together; then its status change, from the
        status that statement replaced, in the same transaction. Nothing but the status is
        written to the action. `MISSING`, `NOT_PERMITTED` or `TRANSITION` when it wrote nothing,
        in that order of precedence (ADR-0003-C48, Q-C A). The action's customer is locked first
        (ADR-0003-C54), so a reassignment of it in flight is waited for, never written past."""
        conditions = [
            ActionRow.id == action_id,
            _in_scope(scope),
            ActionRow.status.in_(sorted(s.value for s in sources)),
        ]
        if changer.owner_only:
            conditions.append(ActionRow.owner_subject == changer.subject)
        with self._connection() as connection:
            # ADR-0003-C54: the customer is found by identifier alone only to pick the row to
            # lock; the scoped statement below, started after the lock, decides the answer.
            customer_id = connection.execute(
                select(ActionRow.customer_id).where(ActionRow.id == action_id)
            ).scalar_one_or_none()
            if customer_id is not None:
                connection.execute(
                    select(CustomerRow.id)
                    .where(CustomerRow.id == customer_id)
                    .with_for_update(read=True, key_share=True)
                )
            replaced: Row[Any] | None = connection.execute(
                update(ActionRow)
                .where(*conditions)
                .values(status=draft.target.value)
                .returning(ActionRow.id, literal_column("old.status"))
            ).first()
            if replaced is None:
                return _unchanged(connection, scope, changer, action_id)
            written, from_status = replaced
            next_position = (
                select(func.coalesce(func.max(ActionStatusChangeRow.position), 0) + 1)
                .where(ActionStatusChangeRow.action_id == written)
                .scalar_subquery()
            )
            connection.execute(
                insert(ActionStatusChangeRow).values(
                    id=new_identifier(),
                    action_id=written,
                    position=next_position,
                    from_status=from_status,
                    to_status=draft.target.value,
                    changer_subject=changer.subject,
                    by_manager=draft.by_manager,
                    changed_at=draft.changed_at,
                )
            )
            found = _read_back(connection, scope, written)
            connection.commit()
        return found

    def edit(
        self, scope: VisibilityScope, editor: ActionEditor, action_id: uuid.UUID, text: ActionText
    ) -> Action | NotWritten:
        """The action's description and due date, written by one `UPDATE` that selects the action
        by identifier under the action scope with its owner and its author both the editor
        (ADR-0003-C49). Nothing else is written and no status change is recorded. The action's
        customer is locked first, as for a status change (ADR-0003-C54)."""
        with self._connection() as connection:
            # ADR-0003-C54: the customer is found by identifier alone only to pick the row to
            # lock; the scoped statement below, started after the lock, decides the answer.
            customer_id = connection.execute(
                select(ActionRow.customer_id).where(ActionRow.id == action_id)
            ).scalar_one_or_none()
            if customer_id is not None:
                connection.execute(
                    select(CustomerRow.id)
                    .where(CustomerRow.id == customer_id)
                    .with_for_update(read=True, key_share=True)
                )
            written = connection.execute(
                update(ActionRow)
                .where(
                    ActionRow.id == action_id,
                    ActionRow.owner_subject == editor.subject,
                    ActionRow.author_subject == editor.subject,
                    _in_scope(scope),
                )
                .values(description=text.description, due_date=text.due_date)
                .returning(ActionRow.id)
            ).scalar_one_or_none()
            if written is None:
                if not _visible(connection, scope, action_id):
                    return NotWritten.MISSING
                return NotWritten.NOT_PERMITTED
            found = _read_back(connection, scope, written)
            connection.commit()
        return found


def _unchanged(
    connection: Connection, scope: VisibilityScope, changer: StatusChanger, action_id: uuid.UUID
) -> NotWritten:
    """Why a scoped status change wrote nothing, asked under the same scope in the same
    transaction: outside it the action is missing whatever its owner or status (scope first);
    inside it, a caller the owner condition refuses is not permitted (permission before the
    transition, Q-C A); otherwise only the stored status failed. Only a reassignment changes an
    action's owner or its customer's, and it waits for the customer lock this transaction holds,
    so this is judged on what the refused statement saw."""
    owned = connection.execute(
        select(ActionRow.owner_subject == changer.subject).where(
            ActionRow.id == action_id, _in_scope(scope)
        )
    ).first()
    if owned is None:
        return NotWritten.MISSING
    if changer.owner_only and not owned[0]:
        return NotWritten.NOT_PERMITTED
    return NotWritten.TRANSITION


# The statuses an action moves with its customer in: To do and In progress (G-2 A).
_OPEN = sorted(status.value for status in (ActionStatus.TO_DO, ActionStatus.IN_PROGRESS))


def reassign_open_actions(
    connection: Connection, scope: VisibilityScope, customer_ids: Sequence[uuid.UUID], target: str
) -> None:
    """Every action of the named customers in To do or In progress, whoever owns it and whose
    owner is not `target`, owned by `target` from now on (G-2 A; the EKO-3-07 addendum,
    ADR-0003-C52). Selected by customer, never by previous owner; nothing but the owner is written
    and no status change is recorded. On the reassignment's connection, after its visits and
    before its customer statement; never commits."""
    connection.execute(
        update(ActionRow)
        .where(
            ActionRow.customer_id.in_(customer_ids),
            ActionRow.status.in_(_OPEN),
            ActionRow.owner_subject != target,
            _in_scope(scope),
        )
        .values(owner_subject=target)
    )
