"""Visits in PostgreSQL: the only module that reads or writes the visit table (ADR-0003-C35, the
EKO-4-01 addendum's ADR-0003-C42).

Every function here takes a scope as a required argument and applies it in the statement that
selects or writes the rows: a visit read or list answers a caller holding `rep` without `manager`
the visits it owns and the visits whose customer it owns (ADR-0003-C42 as restated by EKO-3-07,
G-11 A), and the customer a create names is selected under the caller's own-records scope in the
transaction that inserts the visit. A visit outside the scope is never loaded, so "not visible" and
"missing" are the same `None`. The customer values a visit is shown with are read in the visit's
statement, and only when the caller's scope holds that customer; otherwise the answer carries the
customer's identifier alone (A-3 A, G-6 A).

A change (EKO-4-02; the ADR-0003 addendum of 2026-11-28, ADR-0003-C44) takes the own-records
scope only, and, for a caller holding `rep` without `manager`, the condition that the visit's
customer is its own too (G-10 A); its `UPDATE` carries both and the state conditions together, so
the state is judged on the row that statement selects, in the transaction that writes it; only
when it wrote nothing is the reason asked, under the same scope and condition, so a visit outside
them is missing whatever its state.

A reassignment (EKO-3-07) writes the owner of a customer's future visits and their transfer marks
through the functions at the end, on the connection of the customer store's transaction; they never
commit. A visit is selected by its customer, never by its previous owner.

The one write that selects visits by their customer is the cancellation an archive makes
(EKO-4-06, ADR-0003-C51): a statement that commits nothing, run in the archive's transaction by
`app.data.customers`, under the archive's customer scope rather than the visit's own owner.

Since EKO-5-02, a store built with a `CalendarQueue` writes, in the transaction of each change
that alters something the visit's calendar event holds, the event record and its job (a create on
plan, an update when the times or own address change, a deletion on cancel), through
`app.data.calendar_events`, after the visit's own row; a change that alters nothing the event holds
queues nothing. A visit read and list answer the Unsynchronised flag through the visit's own scoped
statement (the EKO-5-02 addendum draft, section 2). No visit write reads a calendar link.

Since EKO-5-03 a visit read and list answer the stored Awaiting-decision state too. No change here
writes it: an edit keeps it, and an edit of a visit in that state is accepted after its end as well
(C-4 A, Q-9 A); its event record is "deleted", so the change queues nothing for the calendar.

Since EKO-5-04 the owner's decision is the one way out of that state (the addendum draft, sections
1 to 3; Q-A1 A, Q-A2 A, Q-A3 A, Q-A6 A). Each decision is one `UPDATE` under the own-records scope
and the customer condition that also requires the visit Awaiting decision and not cancelled, so
two decisions on one visit serialise on its row and the second selects nothing. The reschedule
first locks the visit's customer `FOR SHARE`, so it serialises with an archive or a reassignment
of that customer, which never select an ended visit. It writes the times, Moved and clears the
state, then, in the same transaction, a new event record
with its create under a new identifier; the "deleted" record is left as it is and gets no job.
The cancel writes `cancelled` only and queues what a cancel queues, which for a "deleted" record
is nothing. The prompt read selects exactly what a decision could write, never under the
visibility scope.

A period arrives as two instants, already computed from Europe/Warsaw dates by
`app.domain.warsaw`; no time-zone arithmetic happens in SQL (ADR-0002-C8). Identifiers are UUIDv4
values generated here, never by the database (ADR-0006). Nothing here reads a clock: the state is
derived by the service from its injected one.
"""

import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Connection,
    Exists,
    Row,
    Select,
    Text,
    and_,
    case,
    exists,
    false,
    func,
    insert,
    literal_column,
    null,
    or_,
    select,
    true,
    update,
)
from sqlalchemy import DateTime as DateTimeType
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased

from app.data import calendar_events
from app.data.calendar_events import CalendarQueue
from app.data.database import Database
from app.data.models import CustomerRow, VisitCalendarSyncRow, VisitCalendarTransferRow, VisitRow
from app.data.sessions import StorageUnavailable
from app.domain.calendar_events import JobKind
from app.domain.customers import Address
from app.domain.ownership import AllRecords, OwnCustomer, OwnedBy, VisibilityScope
from app.domain.visits import (
    NotChanged,
    NotDecided,
    NotPlanned,
    Visit,
    VisitChange,
    VisitCustomer,
    VisitDraft,
    VisitTimes,
)
from app.domain.warsaw import Period

logger = logging.getLogger(__name__)

# The visit's customer inside a correlated condition; an alias, so a statement that already joins
# the customer table does not correlate it away.
_Customer = aliased(CustomerRow)


def new_identifier() -> uuid.UUID:
    """A random (version 4) identifier: no state a restore could rewind."""
    return uuid.uuid4()


def _customer_owned_by(scope: OwnedBy) -> Exists:
    """The visit's customer is owned by the scope's subject, correlated to the visit row."""
    return exists().where(
        _Customer.id == VisitRow.customer_id, _Customer.owner_subject == scope.subject
    )


def visit_visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The visit scope (ADR-0003-C42 as restated by EKO-3-07, G-11 A): a caller holding `rep`
    without `manager` reads a visit it owns or whose customer it owns; every visit for `manager`.
    The one predicate of every visit read and list, and of the notes of a visit."""
    if isinstance(scope, AllRecords):
        return true()
    return or_(VisitRow.owner_subject == scope.subject, _customer_owned_by(scope))


def visit_writable(scope: OwnedBy, customer: OwnCustomer | None) -> ColumnElement[bool]:
    """The customer condition a visit write adds to the own-records scope (G-10 A): the visit's
    customer is the scope's subject's own too."""
    if customer is None:
        return true()
    if customer.subject != scope.subject:
        raise ValueError("the customer condition is the scope's own subject's")
    return _customer_owned_by(scope)


def _customer_shown(scope: VisibilityScope, written: bool) -> ColumnElement[bool]:
    """Whether the visit's customer values are answered: when the caller's scope holds the
    customer, on the customer row the visit's statement joins (G-6 A). A visit a write just
    selected under the own-records scope is in its writer's scope with its customer: a rep writes
    only on its own customer's visits, and a caller holding `manager` reads every customer."""
    if written or isinstance(scope, AllRecords):
        return true()
    return CustomerRow.owner_subject == scope.subject


def _shown(scope: VisibilityScope, written: bool = False) -> Select[Any]:
    """A visit with the customer values it is shown with, in one statement under the visit's
    scope; a customer value outside the caller's scope is read as NULL, never loaded."""
    held = _customer_shown(scope, written)
    return (
        select(
            VisitRow.id,
            VisitRow.starts_at,
            VisitRow.ends_at,
            VisitRow.own_address,
            VisitRow.moved,
            VisitRow.cancelled,
            func.coalesce(VisitCalendarSyncRow.unsynchronised, false()),
            VisitRow.awaiting_decision,
            CustomerRow.id,
            *(
                case((held, column), else_=null())
                for column in (
                    CustomerRow.name,
                    CustomerRow.street,
                    CustomerRow.postal_code,
                    CustomerRow.town,
                    CustomerRow.voivodeship,
                    CustomerRow.county,
                )
            ),
        )
        .join(CustomerRow, CustomerRow.id == VisitRow.customer_id)
        .outerjoin(VisitCalendarSyncRow, VisitCalendarSyncRow.visit_id == VisitRow.id)
        .where(visit_visible(scope))
    )


def _utc(instant: datetime) -> datetime:
    return instant.astimezone(UTC)


def _visit(row: Row[Any]) -> Visit:
    (
        visit_id,
        starts_at,
        ends_at,
        own_address,
        moved,
        cancelled,
        unsynchronised,
        awaiting_decision,
        customer_id,
        name,
        *place,
    ) = row
    return Visit(
        id=visit_id,
        customer=VisitCustomer(customer_id, name, Address(*place)),
        starts_at=_utc(starts_at),
        ends_at=_utc(ends_at),
        own_address=own_address,
        moved=moved,
        cancelled=cancelled,
        unsynchronised=bool(unsynchronised),
        awaiting_decision=awaiting_decision,
    )


def _lock_customer(connection: Connection, scope: OwnedBy, visit_id: uuid.UUID) -> None:
    """The customer of the scope's own visit locked `FOR SHARE` until the transaction ends, before
    the visit row: the order of an archive and of a reassignment, which this lock waits for and
    holds back. It selects nothing for a caller who does not own the visit."""
    connection.execute(
        select(CustomerRow.id)
        .join(VisitRow, VisitRow.customer_id == CustomerRow.id)
        .where(VisitRow.id == visit_id, VisitRow.owner_subject == scope.subject)
        .with_for_update(read=True, of=CustomerRow)
    )


def _find(
    connection: Connection, scope: VisibilityScope, visit_id: uuid.UUID, written: bool = False
) -> Visit | None:
    row = connection.execute(_shown(scope, written).where(VisitRow.id == visit_id)).first()
    return None if row is None else _visit(row)


# The visit's customer is not archived (Q-4 A), correlated to the visit being written.
_ACTIVE_CUSTOMER: Exists = exists().where(
    CustomerRow.id == VisitRow.customer_id, CustomerRow.archived_at.is_(None)
)


def _unchanged(
    connection: Connection,
    scope: OwnedBy,
    customer: OwnCustomer | None,
    visit_id: uuid.UUID,
    now: datetime,
    after_the_end: bool = False,
) -> NotChanged:
    """Why a scoped change wrote nothing, asked under the same scope and customer condition in the
    same transaction: a visit outside them is missing whatever its state (scope before state).
    With `after_the_end`, a visit Awaiting decision is not Held (Q-9 A)."""
    ended = VisitRow.ends_at <= now
    if after_the_end:
        ended = and_(ended, VisitRow.awaiting_decision.is_(False))
    row = connection.execute(
        select(VisitRow.cancelled, ended).where(
            VisitRow.id == visit_id,
            VisitRow.owner_subject == scope.subject,
            visit_writable(scope, customer),
        )
    ).first()
    if row is None:
        return NotChanged.MISSING
    cancelled, held = row
    if cancelled:
        return NotChanged.CANCELLED
    if held:
        return NotChanged.HELD
    # Inside the scope, neither cancelled nor Held: only the customer's state failed.
    return NotChanged.ARCHIVED


def _decidable(scope: OwnedBy, customer: OwnCustomer | None) -> ColumnElement[bool]:
    """A visit the scope's subject may decide (ADR-0003-C44, the EKO-5-04 addendum): its own,
    under the customer condition, Awaiting decision and not cancelled. The selection of the prompt
    read and of both decisions' writing statement."""
    return and_(
        VisitRow.owner_subject == scope.subject,
        visit_writable(scope, customer),
        VisitRow.awaiting_decision.is_(True),
        VisitRow.cancelled.is_(False),
    )


def _undecided(
    connection: Connection, scope: OwnedBy, customer: OwnCustomer | None, visit_id: uuid.UUID
) -> NotDecided:
    """Why a decision wrote nothing, asked under the same scope and customer condition in the
    same transaction: a visit outside them is missing whatever its state (scope before state)."""
    row = connection.execute(
        select(and_(VisitRow.awaiting_decision.is_(True), VisitRow.cancelled.is_(False))).where(
            VisitRow.id == visit_id,
            VisitRow.owner_subject == scope.subject,
            visit_writable(scope, customer),
        )
    ).first()
    if row is None:
        return NotDecided.MISSING
    if not row[0]:
        return NotDecided.NOT_AWAITING
    # Own and Awaiting decision: only the customer's state failed.
    return NotDecided.ARCHIVED


def _customer_visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The customer scope, on the customer's own owner: the scope of an archive (C51)."""
    if isinstance(scope, AllRecords):
        return true()
    return CustomerRow.owner_subject == scope.subject


def cancel_on_archive(
    connection: Connection, scope: VisibilityScope, customer_id: uuid.UUID, at: datetime
) -> list[uuid.UUID]:
    """In the open transaction of the archive that moved `customer_id` from active to archived,
    `cancelled` set on every visit of that customer not cancelled and ending after `at` (Planned
    at that instant, under way included), whoever owns the visit; nothing else of the row is
    written and nothing is committed here (ADR-0003-C51, Q-C A). The customer is selected under
    the archive's own scope in the same statement, never under the visit's owner (C44 governs only
    a visit named by identifier). The visits it cancelled, for their events' deletions."""
    if at.utcoffset() is None:
        raise ValueError("an instant needs its offset")
    return list(
        connection.execute(
            update(VisitRow)
            .where(
                VisitRow.customer_id == customer_id,
                VisitRow.cancelled.is_(False),
                VisitRow.ends_at > at,
                exists().where(CustomerRow.id == VisitRow.customer_id, _customer_visible(scope)),
            )
            .values(cancelled=True)
            .returning(VisitRow.id)
        ).scalars()
    )


def open_visits_of(
    connection: Connection, scope: VisibilityScope, customer_id: uuid.UUID, now: datetime
) -> list[tuple[uuid.UUID, str | None]]:
    """In a customer change's transaction, the visits of that customer that are neither cancelled
    nor ended at `now`, with their own address, under the change's customer scope (Q-1 A); for
    the updates of their events. Reads only; never commits."""
    rows = connection.execute(
        select(VisitRow.id, VisitRow.own_address)
        .where(
            VisitRow.customer_id == customer_id,
            VisitRow.cancelled.is_(False),
            VisitRow.ends_at > now,
            exists().where(CustomerRow.id == VisitRow.customer_id, _customer_visible(scope)),
        )
        .order_by(VisitRow.id)
    ).all()
    return [(visit_id, own_address) for visit_id, own_address in rows]


# PostgreSQL 18's `RETURNING old.…`: a changed visit's values before its `UPDATE`.
_OLD_STARTS = literal_column("old.starts_at", DateTimeType(timezone=True))
_OLD_ENDS = literal_column("old.ends_at", DateTimeType(timezone=True))
_OLD_OWN_ADDRESS = literal_column("old.own_address", Text)


class VisitStore:
    def __init__(self, database: Database, calendar: CalendarQueue | None = None) -> None:
        self._engine = database.engine
        # None for a store that queues no calendar job: tooling that writes no visit for a user
        # (the restore checks); every store a request uses is built with the queue.
        self._calendar = calendar

    def _queued_at(self, now: datetime | None) -> datetime | None:
        if self._calendar is None:
            return None
        if now is None or now.utcoffset() is None:
            raise ValueError("a change that queues a calendar job needs its instant")
        return now

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters, here personal data.
            logger.warning("visit storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    def create(
        self, scope: OwnedBy, draft: VisitDraft, now: datetime | None = None
    ) -> Visit | NotPlanned:
        """The visit, owned by the scope's subject, for the customer `draft` names, which the
        same scope must select: another owner's customer is missing whatever its state, and only
        then is an own customer's archived state judged (scope before state). The state is read
        from the row the scoped statement selected and locks `FOR SHARE`, in the transaction that
        inserts the visit: a reassignment, an archive or an edit of the customer makes it wait, and
        PostgreSQL then judges the owner and the state again on the committed row, so a visit is
        never stored for a customer that has just moved away (Reviewer R-01 of EKO-3-07) or was
        just archived (#391). An archive that comes second waits for this commit and cancels the
        new visit; `FOR KEY SHARE` would not conflict with an archive's `UPDATE`. With a calendar
        queue, the event record and its create are written last, in the same transaction."""
        queued_at = self._queued_at(now)
        visit_id = new_identifier()
        with self._connection() as connection:
            selected = connection.execute(
                select(CustomerRow.archived_at.is_not(None))
                .where(
                    CustomerRow.id == draft.customer_id,
                    CustomerRow.owner_subject == scope.subject,
                )
                .with_for_update(read=True)
            ).first()
            if selected is None:
                return NotPlanned.MISSING
            if selected[0]:
                return NotPlanned.ARCHIVED
            connection.execute(
                insert(VisitRow).values(
                    id=visit_id,
                    customer_id=draft.customer_id,
                    owner_subject=scope.subject,
                    starts_at=draft.starts_at,
                    ends_at=draft.ends_at,
                    own_address=draft.own_address,
                )
            )
            found = _find(connection, scope, visit_id, written=True)
            if found is None:
                # The row this transaction inserted, read back under the same scope; raised
                # before the commit, so leaving the block rolls the insert back.
                raise RuntimeError("a planned visit could not be read back")
            if self._calendar is not None and queued_at is not None:
                event_id = self._calendar.new_event_id(visit_id)
                calendar_events.record_create(
                    connection, visit_id, scope.subject, event_id, queued_at
                )
            connection.commit()
        return found

    def find(self, scope: VisibilityScope, visit_id: uuid.UUID) -> Visit | None:
        """The visit by identifier and scope."""
        with self._connection() as connection:
            return _find(connection, scope, visit_id)

    def find_all(
        self, scope: VisibilityScope, period: Period | None, owned: OwnedBy | None = None
    ) -> list[Visit]:
        """Every visit in the scope, or those whose start falls in the half-open `period`, the
        period's condition joined to the scope's by AND in one statement (ADR-0003 addendum of
        EKO-3-04), as is `owned`'s: only the visits that subject owns (EKO-4-14). In start order,
        the identifier breaking ties so the answer is stable."""
        statement = _shown(scope).order_by(VisitRow.starts_at, VisitRow.id)
        if owned is not None:
            statement = statement.where(VisitRow.owner_subject == owned.subject)
        if period is not None:
            statement = statement.where(
                VisitRow.starts_at >= period.starts, VisitRow.starts_at < period.ends
            )
        with self._connection() as connection:
            return [_visit(row) for row in connection.execute(statement).all()]

    def find_awaiting_decision(self, scope: OwnedBy, customer: OwnCustomer | None) -> list[Visit]:
        """The prompt read: the visits the scope's subject could decide, in start order, the
        identifier breaking ties (the EKO-5-04 addendum, ADR-0003-C57). The customer values follow
        the visit read's rule: a rep's own customer under the customer condition, every customer
        for a caller holding `manager`."""
        statement = (
            _shown(scope, written=True)
            .where(_decidable(scope, customer))
            .order_by(VisitRow.starts_at, VisitRow.id)
        )
        with self._connection() as connection:
            return [_visit(row) for row in connection.execute(statement).all()]

    def decide_reschedule(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        visit_id: uuid.UUID,
        times: VisitTimes,
        now: datetime,
    ) -> Visit | NotDecided:
        """The owner's reschedule decision: the new times, Moved set and Awaiting decision
        cleared, only while the visit is decidable and its customer active; its stored times are
        not judged against the clock. Then, in the same transaction, a new event record and its
        create under a new identifier (ADR-0006-C16); the "deleted" record is left untouched.

        The visit's customer row is locked `FOR SHARE` first, the lock order of an archive and a
        reassignment (customer, then visits): neither selects an ended visit, so the visit row
        alone does not serialise the decision with them, and `FOR KEY SHARE` would not wait for
        an archive's `UPDATE` of a non-key column. The writing `UPDATE` is a later statement, so
        it judges the customer as that archive or reassignment committed it (Reviewer R-01 of
        EKO-5-04)."""
        if now.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        queued_at = self._queued_at(now)
        with self._connection() as connection:
            _lock_customer(connection, scope, visit_id)
            written = connection.execute(
                update(VisitRow)
                .where(VisitRow.id == visit_id, _decidable(scope, customer), _ACTIVE_CUSTOMER)
                .values(
                    starts_at=times.starts_at,
                    ends_at=times.ends_at,
                    moved=True,
                    awaiting_decision=False,
                )
                .returning(VisitRow.id)
            ).scalar_one_or_none()
            if written is None:
                return _undecided(connection, scope, customer, visit_id)
            found = _find(connection, scope, written, written=True)
            if found is None:
                # The row the scoped UPDATE wrote, read back under the same scope and
                # transaction; raised before the commit, so leaving the block rolls it back.
                raise RuntimeError("a decided visit could not be read back")
            if self._calendar is not None and queued_at is not None:
                event_id = self._calendar.new_event_id(written)
                calendar_events.record_create(
                    connection, written, scope.subject, event_id, queued_at
                )
            connection.commit()
        return found

    def decide_cancel(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        visit_id: uuid.UUID,
        now: datetime,
    ) -> Visit | NotDecided:
        """The owner's cancel decision: `cancelled` set, only while the visit is decidable, its
        customer archived or not; nothing else of the row is written. It queues what a cancel
        queues: a "deleted" record is not removable, so nothing is sent for the deleted event.
        It holds no customer lock either, so a customer reassigned since the `UPDATE` is shown by
        its identifier only, as `cancel` shows it (ADR-0003-C53)."""
        if now.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        queued_at = self._queued_at(now)
        with self._connection() as connection:
            written = connection.execute(
                update(VisitRow)
                .where(VisitRow.id == visit_id, _decidable(scope, customer))
                .values(cancelled=True)
                .returning(VisitRow.id)
            ).scalar_one_or_none()
            if written is None:
                return _undecided(connection, scope, customer, visit_id)
            # `customer` is None only for a caller who reads every customer.
            found = _find(connection, scope, written, written=customer is None)
            if found is None:
                raise RuntimeError("a decided visit could not be read back")
            if queued_at is not None:
                calendar_events.queue_jobs(connection, [written], JobKind.DELETE, queued_at)
            connection.commit()
        return found

    def edit(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        visit_id: uuid.UUID,
        change: VisitChange,
        now: datetime,
    ) -> Visit | NotChanged:
        """The visit's times and own address as `change` states them, Moved set when the start
        instant differs from the stored one and never cleared (glossary "Moved"). A visit
        Awaiting decision is changed after its end too and stays Awaiting decision (Q-9 A)."""
        return self._change(
            scope,
            customer,
            visit_id,
            change.times,
            now,
            after_the_end=True,
            own_address=change.own_address,
            moved=or_(VisitRow.moved, VisitRow.starts_at != change.times.starts_at),
        )

    def reschedule(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        visit_id: uuid.UUID,
        times: VisitTimes,
        now: datetime,
    ) -> Visit | NotChanged:
        """The visit's times as `times` states them, Moved set whatever the start (Q-1 A); its own
        address is kept."""
        return self._change(scope, customer, visit_id, times, now, moved=True)

    def _change(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        visit_id: uuid.UUID,
        times: VisitTimes,
        now: datetime,
        after_the_end: bool = False,
        **values: object,
    ) -> Visit | NotChanged:
        """One `UPDATE` selecting the visit by identifier under the owner scope and the customer
        condition, and only while it is not cancelled, not Held at `now` (`ends_at <= now`;
        with `after_the_end`, a visit Awaiting decision is not Held) and its customer is active
        (G-1 A, G-3 A, Q-4 A). The identifier, customer, owner and Awaiting-decision state are
        never written. The customer row is locked first, as in `decide_reschedule`: an archive and
        a reassignment select no ended visit, so only that row serialises them with the edit of an
        ended visit Awaiting decision (#392)."""
        if now.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        queued_at = self._queued_at(now)
        still_open = VisitRow.ends_at > now
        if after_the_end:
            still_open = or_(still_open, VisitRow.awaiting_decision)
        with self._connection() as connection:
            _lock_customer(connection, scope, visit_id)
            row = connection.execute(
                update(VisitRow)
                .where(
                    VisitRow.id == visit_id,
                    VisitRow.owner_subject == scope.subject,
                    visit_writable(scope, customer),
                    VisitRow.cancelled.is_(False),
                    still_open,
                    _ACTIVE_CUSTOMER,
                )
                .values(starts_at=times.starts_at, ends_at=times.ends_at, **values)
                .returning(VisitRow.id, _OLD_STARTS, _OLD_ENDS, _OLD_OWN_ADDRESS)
            ).one_or_none()
            if row is None:
                return _unchanged(connection, scope, customer, visit_id, now, after_the_end)
            written, old_starts, old_ends, old_own_address = row
            # Only what the event holds counts: the times and, for an edit, the own address.
            held_changed = (old_starts, old_ends) != (times.starts_at, times.ends_at) or (
                "own_address" in values and values["own_address"] != old_own_address
            )
            found = _find(connection, scope, written, written=True)
            if found is None:
                # The row the scoped UPDATE wrote, read back under the same scope and
                # transaction; raised before the commit, so leaving the block rolls it back.
                raise RuntimeError("a changed visit could not be read back")
            if held_changed and queued_at is not None:
                calendar_events.queue_jobs(connection, [written], JobKind.UPDATE, queued_at)
            connection.commit()
        return found

    def cancel(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        visit_id: uuid.UUID,
        now: datetime | None = None,
    ) -> Visit | None:
        """The visit cancelled, Planned or Held, its customer archived or not (G-3 A, Q-4 A). One
        already cancelled keeps its row, so a repeat changes nothing (A-7 A); nothing else of the
        row is written, its Moved flag included. `None` for a visit outside the owner scope and
        the customer condition, whatever its state.

        A visit this call cancelled is read back by its identifier under the visit scope, before
        the commit: its customer may have been reassigned since the `UPDATE`, which holds no
        customer lock, and the write stands (#297). A customer that has moved away is then shown
        by its identifier only, as an ordinary read shows it (ADR-0003-C53). Only when nothing was
        written does the customer condition decide between a visit already cancelled and `None`."""
        writable = (VisitRow.id == visit_id, VisitRow.owner_subject == scope.subject)
        queued_at = self._queued_at(now)
        with self._connection() as connection:
            cancelled = connection.execute(
                update(VisitRow)
                .where(*writable, visit_writable(scope, customer), VisitRow.cancelled.is_(False))
                .values(cancelled=True)
                .returning(VisitRow.id)
            ).scalar_one_or_none()
            if cancelled is None:
                # A repeated cancel writes nothing, so it queues nothing either.
                row = connection.execute(
                    _shown(scope, written=True).where(*writable, visit_writable(scope, customer))
                ).first()
                return None if row is None else _visit(row)
            # `customer` is None only for a caller who reads every customer.
            found = _find(connection, scope, cancelled, written=customer is None)
            if found is None:
                # Raised before the commit, so leaving the block rolls the cancel back.
                raise RuntimeError("a cancelled visit could not be read back")
            if queued_at is not None:
                calendar_events.queue_jobs(connection, [cancelled], JobKind.DELETE, queued_at)
            connection.commit()
        return found


def reassign_future_visits(
    connection: Connection,
    scope: VisibilityScope,
    customer_ids: Sequence[uuid.UUID],
    target: str,
    now: datetime,
) -> list[tuple[uuid.UUID, str]]:
    """Every visit of the named customers that is not cancelled and ends after `now`, whoever owns
    it and whose owner is not `target`, owned by `target` from now on (G-1 A; the EKO-3-07
    addendum, ADR-0003-C52); each written visit with the owner it had, from `RETURNING old.…`
    (PostgreSQL 18). Selected by customer, never by previous owner; nothing but the owner is
    written. On the reassignment's connection, before its customer statement; never commits."""
    if now.utcoffset() is None:
        raise ValueError("an instant needs its offset")
    rows = connection.execute(
        update(VisitRow)
        .where(
            VisitRow.customer_id.in_(customer_ids),
            VisitRow.cancelled.is_(False),
            VisitRow.ends_at > now,
            VisitRow.owner_subject != target,
            exists().where(CustomerRow.id == VisitRow.customer_id, _customer_visible(scope)),
        )
        .values(owner_subject=target)
        .returning(VisitRow.id, literal_column("old.owner_subject", Text))
    ).all()
    return [(visit_id, previous) for visit_id, previous in rows]


def mark_for_transfer(
    connection: Connection, moved: Sequence[tuple[uuid.UUID, str]], at: datetime
) -> None:
    """One transfer mark per visit a reassignment wrote, holding the owner it had and the
    reassignment's instant; a visit already marked keeps its mark as first written, so after
    A to B to A it stays (G-4 A and its refinement A; ADR-0006-C16, C27). The insert of the
    reassignment's transaction, last; never commits."""
    if at.utcoffset() is None:
        raise ValueError("an instant needs its offset")
    if not moved:
        return
    connection.execute(
        postgresql.insert(VisitCalendarTransferRow)
        .values(
            [
                {"visit_id": visit_id, "from_owner_subject": previous, "reassigned_at": at}
                for visit_id, previous in moved
            ]
        )
        .on_conflict_do_nothing(index_elements=[VisitCalendarTransferRow.visit_id])
    )
