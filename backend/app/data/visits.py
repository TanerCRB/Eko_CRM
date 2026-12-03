"""Visits in PostgreSQL: the only module that reads or writes the visit table (ADR-0003-C35, the
EKO-4-01 addendum's ADR-0003-C42).

Every function here takes a scope as a required argument and applies it in the statement that
selects or writes the rows: a visit read or list compares the visit's own `owner_subject`, never
its customer's, and the customer a create names is selected under the caller's own-records scope
in the transaction that inserts the visit. A visit outside the scope is never loaded, so "not
visible" and "missing" are the same `None`. The customer values a visit is shown with are read in
the visit's statement, under the visit's scope (A-3 A).

A change (EKO-4-02; the ADR-0003 addendum of 2026-11-28, ADR-0003-C44) takes the own-records
scope only, and its `UPDATE` carries that scope and the state conditions together, so the state
is judged on the row that statement selects, in the transaction that writes it; only when it
wrote nothing is the reason asked, under the same scope, so another owner's visit is missing
whatever its state.

The one write that selects visits by their customer is the cancellation an archive makes
(EKO-4-06, ADR-0003-C51): a statement that commits nothing, run in the archive's transaction by
`app.data.customers`, under the archive's customer scope rather than the visit's own owner.

A period arrives as two instants, already computed from Europe/Warsaw dates by
`app.domain.warsaw`; no time-zone arithmetic happens in SQL (ADR-0002-C8). Identifiers are UUIDv4
values generated here, never by the database (ADR-0006). Nothing here reads a clock: the state is
derived by the service from its injected one.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Connection,
    Exists,
    Row,
    Select,
    exists,
    insert,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.exc import SQLAlchemyError

from app.data.database import Database
from app.data.models import CustomerRow, VisitRow
from app.data.sessions import StorageUnavailable
from app.domain.customers import Address
from app.domain.ownership import AllRecords, OwnedBy, VisibilityScope
from app.domain.visits import (
    NotChanged,
    NotPlanned,
    Visit,
    VisitChange,
    VisitCustomer,
    VisitDraft,
    VisitTimes,
)
from app.domain.warsaw import Period

logger = logging.getLogger(__name__)


def new_identifier() -> uuid.UUID:
    """A random (version 4) identifier: no state a restore could rewind."""
    return uuid.uuid4()


def _visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The visit scope, on the visit's own owner (ADR-0003-C42)."""
    if isinstance(scope, AllRecords):
        return true()
    return VisitRow.owner_subject == scope.subject


def _shown(scope: VisibilityScope) -> Select[Any]:
    """A visit with the customer values it is shown with, in one statement under the visit's
    scope; the customer's own owner is never compared."""
    return (
        select(
            VisitRow.id,
            VisitRow.starts_at,
            VisitRow.ends_at,
            VisitRow.own_address,
            VisitRow.moved,
            VisitRow.cancelled,
            CustomerRow.id,
            CustomerRow.name,
            CustomerRow.street,
            CustomerRow.postal_code,
            CustomerRow.town,
            CustomerRow.voivodeship,
            CustomerRow.county,
        )
        .join(CustomerRow, CustomerRow.id == VisitRow.customer_id)
        .where(_visible(scope))
    )


def _utc(instant: datetime) -> datetime:
    return instant.astimezone(UTC)


def _visit(row: Row[Any]) -> Visit:
    visit_id, starts_at, ends_at, own_address, moved, cancelled, customer_id, name, *place = row
    return Visit(
        id=visit_id,
        customer=VisitCustomer(customer_id, name, Address(*place)),
        starts_at=_utc(starts_at),
        ends_at=_utc(ends_at),
        own_address=own_address,
        moved=moved,
        cancelled=cancelled,
    )


def _find(connection: Connection, scope: VisibilityScope, visit_id: uuid.UUID) -> Visit | None:
    row = connection.execute(_shown(scope).where(VisitRow.id == visit_id)).first()
    return None if row is None else _visit(row)


# The visit's customer is not archived (Q-4 A), correlated to the visit being written.
_ACTIVE_CUSTOMER: Exists = exists().where(
    CustomerRow.id == VisitRow.customer_id, CustomerRow.archived_at.is_(None)
)


def _unchanged(
    connection: Connection, scope: OwnedBy, visit_id: uuid.UUID, now: datetime
) -> NotChanged:
    """Why a scoped change wrote nothing, asked under the same scope in the same transaction: a
    visit outside it is missing whatever its state (scope before state)."""
    row = connection.execute(
        select(VisitRow.cancelled, VisitRow.ends_at <= now).where(
            VisitRow.id == visit_id, VisitRow.owner_subject == scope.subject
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


def _customer_visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The customer scope, on the customer's own owner: the scope of an archive (C51)."""
    if isinstance(scope, AllRecords):
        return true()
    return CustomerRow.owner_subject == scope.subject


def cancel_on_archive(
    connection: Connection, scope: VisibilityScope, customer_id: uuid.UUID, at: datetime
) -> None:
    """In the open transaction of the archive that moved `customer_id` from active to archived,
    `cancelled` set on every visit of that customer not cancelled and ending after `at` (Planned
    at that instant, under way included), whoever owns the visit; nothing else of the row is
    written and nothing is committed here (ADR-0003-C51, Q-C A). The customer is selected under
    the archive's own scope in the same statement, never under the visit's owner (C44 governs only
    a visit named by identifier)."""
    if at.utcoffset() is None:
        raise ValueError("an instant needs its offset")
    connection.execute(
        update(VisitRow)
        .where(
            VisitRow.customer_id == customer_id,
            VisitRow.cancelled.is_(False),
            VisitRow.ends_at > at,
            exists().where(CustomerRow.id == VisitRow.customer_id, _customer_visible(scope)),
        )
        .values(cancelled=True)
    )


class VisitStore:
    def __init__(self, database: Database) -> None:
        self._engine = database.engine

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters, here personal data.
            logger.warning("visit storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    def create(self, scope: OwnedBy, draft: VisitDraft) -> Visit | NotPlanned:
        """The visit, owned by the scope's subject, for the customer `draft` names, which the
        same scope must select: another owner's customer is missing whatever its state, and only
        then is an own customer's archived state judged (scope before state). The state is read
        from the row the scoped statement selected, in the transaction that inserts the visit."""
        visit_id = new_identifier()
        with self._connection() as connection:
            selected = connection.execute(
                select(CustomerRow.archived_at.is_not(None)).where(
                    CustomerRow.id == draft.customer_id,
                    CustomerRow.owner_subject == scope.subject,
                )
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
            found = _find(connection, scope, visit_id)
            if found is None:
                # The row this transaction inserted, read back under the same scope; raised
                # before the commit, so leaving the block rolls the insert back.
                raise RuntimeError("a planned visit could not be read back")
            connection.commit()
        return found

    def find(self, scope: VisibilityScope, visit_id: uuid.UUID) -> Visit | None:
        """The visit by identifier and scope."""
        with self._connection() as connection:
            return _find(connection, scope, visit_id)

    def find_all(self, scope: VisibilityScope, period: Period | None) -> list[Visit]:
        """Every visit in the scope, or those whose start falls in the half-open `period`, the
        period's condition joined to the scope's by AND in one statement (ADR-0003 addendum of
        EKO-3-04). In start order, the identifier breaking ties so the answer is stable."""
        statement = _shown(scope).order_by(VisitRow.starts_at, VisitRow.id)
        if period is not None:
            statement = statement.where(
                VisitRow.starts_at >= period.starts, VisitRow.starts_at < period.ends
            )
        with self._connection() as connection:
            return [_visit(row) for row in connection.execute(statement).all()]

    def edit(
        self, scope: OwnedBy, visit_id: uuid.UUID, change: VisitChange, now: datetime
    ) -> Visit | NotChanged:
        """The visit's times and own address as `change` states them, Moved set when the start
        instant differs from the stored one and never cleared (glossary "Moved")."""
        return self._change(
            scope,
            visit_id,
            change.times,
            now,
            own_address=change.own_address,
            moved=or_(VisitRow.moved, VisitRow.starts_at != change.times.starts_at),
        )

    def reschedule(
        self, scope: OwnedBy, visit_id: uuid.UUID, times: VisitTimes, now: datetime
    ) -> Visit | NotChanged:
        """The visit's times as `times` states them, Moved set whatever the start (Q-1 A); its own
        address is kept."""
        return self._change(scope, visit_id, times, now, moved=True)

    def _change(
        self,
        scope: OwnedBy,
        visit_id: uuid.UUID,
        times: VisitTimes,
        now: datetime,
        **values: object,
    ) -> Visit | NotChanged:
        """One `UPDATE` selecting the visit by identifier under the owner scope, and only while it
        is not cancelled, not Held at `now` (`ends_at <= now`) and its customer is active (G-1 A,
        G-3 A, Q-4 A). The identifier, customer and owner are never written."""
        if now.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        with self._connection() as connection:
            written = connection.execute(
                update(VisitRow)
                .where(
                    VisitRow.id == visit_id,
                    VisitRow.owner_subject == scope.subject,
                    VisitRow.cancelled.is_(False),
                    VisitRow.ends_at > now,
                    _ACTIVE_CUSTOMER,
                )
                .values(starts_at=times.starts_at, ends_at=times.ends_at, **values)
                .returning(VisitRow.id)
            ).scalar_one_or_none()
            if written is None:
                return _unchanged(connection, scope, visit_id, now)
            found = _find(connection, scope, written)
            if found is None:
                # The row the scoped UPDATE wrote, read back under the same scope and
                # transaction; raised before the commit, so leaving the block rolls it back.
                raise RuntimeError("a changed visit could not be read back")
            connection.commit()
        return found

    def cancel(self, scope: OwnedBy, visit_id: uuid.UUID) -> Visit | None:
        """The visit cancelled, Planned or Held, its customer archived or not (G-3 A, Q-4 A). One
        already cancelled keeps its row, so a repeat changes nothing (A-7 A); nothing else of the
        row is written, its Moved flag included."""
        with self._connection() as connection:
            connection.execute(
                update(VisitRow)
                .where(
                    VisitRow.id == visit_id,
                    VisitRow.owner_subject == scope.subject,
                    VisitRow.cancelled.is_(False),
                )
                .values(cancelled=True)
            )
            found = _find(connection, scope, visit_id)
            connection.commit()
        return found
