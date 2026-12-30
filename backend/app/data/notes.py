"""Notes in PostgreSQL: the only module that reads or writes the note table (ADR-0003-C35; the
EKO-4-03 addendum's ADR-0003-C45 and C46).

Every function here takes a scope as a required argument and applies it in the statement that
selects or writes the rows. A note's owner is its customer's owner, so the note scope compares
`customer.owner_subject` of the note's customer, joined in the same statement; never its visit's
owner. Since EKO-3-07 (ADR-0003-C45 as restated, G-7 A) a caller holding `rep` without `manager`
also reads a note it authored on a visit it owns, which is how the previous owner of a reassigned
customer keeps its own notes on its own past visits. A note outside the scope is never loaded, so
"not visible" and "missing" are the same `None`.

A note on a visit is written on a visit the own-records scope selects (`visit.owner_subject`, as
ADR-0003-C44 selects a visit to change) and, for a caller holding `rep` without `manager`, whose
customer it owns (G-10 A); its customer is that visit's `customer_id`, read in the transaction that
inserts the note; a note on a customer is written on a customer the visibility scope selects. An
edit's `UPDATE` carries the customer's scope and the authorship condition together, so a note the
caller reads only as its author on its own visit is never written; only when it wrote nothing is
the reason asked, under the note scope.

The author's display name is read from the copy in the note's own statement, so it reaches only a
caller whose scope holds the note (ADR-0005-C25); the copy's role item is never read. Identifiers
are UUIDv4 values generated here (ADR-0006); the creation instant arrives from the service's
injected clock. Nothing here logs a value of a row.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Connection,
    Row,
    Select,
    and_,
    exists,
    insert,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased

from app.data.database import Database
from app.data.models import CustomerRow, NoteRow, StaffDisplayNameRow, VisitRow
from app.data.sessions import StorageUnavailable
from app.data.visits import visit_visible, visit_writable
from app.domain.notes import Note, NotEdited, NoteDraft
from app.domain.ownership import AllRecords, AuthoredBy, OwnCustomer, OwnedBy, VisibilityScope

logger = logging.getLogger(__name__)


def new_identifier() -> uuid.UUID:
    """A random (version 4) identifier: no state a restore could rewind."""
    return uuid.uuid4()


def _customer_visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The customer scope, on the customer's own owner: the note scope, by join (C45)."""
    if isinstance(scope, AllRecords):
        return true()
    return CustomerRow.owner_subject == scope.subject


# The note's visit inside a correlated condition; an alias, so a statement joining the visit
# table does not correlate it away.
_Visit = aliased(VisitRow)


def note_visible(scope: VisibilityScope) -> ColumnElement[bool]:
    """The note scope (ADR-0003-C45 as restated by EKO-3-07, G-7 A), on a statement joining the
    note's customer: a caller holding `rep` without `manager` reads the notes of the customers it
    owns, of every author, and the notes it authored on a visit it owns; every note for
    `manager`. Reading a visit does not by itself make its notes readable."""
    if isinstance(scope, AllRecords):
        return true()
    on_own_visit = exists().where(
        _Visit.id == NoteRow.visit_id, _Visit.owner_subject == scope.subject
    )
    return or_(
        CustomerRow.owner_subject == scope.subject,
        and_(NoteRow.author_subject == scope.subject, on_own_visit),
    )


def _shown(scope: VisibilityScope, through_visit: bool = False) -> Select[Any]:
    """Notes with their author's name, in one statement under the note scope; or, `through_visit`,
    under the visit scope of the visit each note is on, for the read-back of a note just written
    on a visit the own-records scope selected."""
    statement = (
        select(
            NoteRow.id,
            NoteRow.customer_id,
            NoteRow.visit_id,
            NoteRow.author_subject,
            NoteRow.text,
            NoteRow.by_manager,
            NoteRow.created_at,
            StaffDisplayNameRow.display_name,
        )
        .join(CustomerRow, CustomerRow.id == NoteRow.customer_id)
        .outerjoin(StaffDisplayNameRow, StaffDisplayNameRow.subject == NoteRow.author_subject)
    )
    if through_visit:
        return statement.join(VisitRow, VisitRow.id == NoteRow.visit_id).where(visit_visible(scope))
    return statement.where(note_visible(scope))


def _listed(scope: VisibilityScope, parent: ColumnElement[bool]) -> Select[Any]:
    """The notes of one parent under the note scope, newest first by creation instant (G-10 A);
    the identifier breaks ties so the answer is stable. An edit never writes the instant, so it
    never moves a note."""
    return _shown(scope).where(parent).order_by(NoteRow.created_at.desc(), NoteRow.id)


def _note(row: Row[Any]) -> Note:
    note_id, customer_id, visit_id, author, text, by_manager, created_at, author_name = row
    return Note(
        id=note_id,
        customer_id=customer_id,
        visit_id=visit_id,
        author_subject=author,
        text=text,
        by_manager=by_manager,
        created_at=created_at.astimezone(UTC),
        author_name=author_name,
    )


def _find(connection: Connection, scope: VisibilityScope, note_id: uuid.UUID) -> Note | None:
    row = connection.execute(_shown(scope).where(NoteRow.id == note_id)).first()
    return None if row is None else _note(row)


def _values(
    note_id: uuid.UUID,
    customer_id: uuid.UUID,
    visit_id: uuid.UUID | None,
    author: AuthoredBy,
    draft: NoteDraft,
) -> dict[str, Any]:
    """A new note's row: its author from the caller, its mark and instant from the draft."""
    return {
        "id": note_id,
        "customer_id": customer_id,
        "visit_id": visit_id,
        "author_subject": author.subject,
        "text": draft.text,
        "by_manager": draft.by_manager,
        "created_at": draft.created_at,
    }


class NoteStore:
    def __init__(self, database: Database) -> None:
        self._engine = database.engine

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters, here a note's text.
            logger.warning("note storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    def create_on_visit(
        self,
        scope: OwnedBy,
        customer: OwnCustomer | None,
        author: AuthoredBy,
        visit_id: uuid.UUID,
        draft: NoteDraft,
    ) -> Note | None:
        """A note on the visit the own-records scope and the customer condition select, linked to
        that visit's customer as read in the same transaction; `None`, storing nothing, when they
        select none. No visit or customer state refuses it (G-5 A).

        The visit's customer row is locked `FOR KEY SHARE` before the visit is judged, and the
        visit is judged by a statement run after the lock is held: a reassignment holding the
        customer `FOR UPDATE` makes the lock wait, and the judging statement then sees what it
        committed (Reviewer R-01 of EKO-3-07). No visit row lock is needed: a visit's owner
        changes only by a reassignment, which locks its customer first and cannot while this
        lock is held."""
        note_id = new_identifier()
        writable = (
            VisitRow.id == visit_id,
            VisitRow.owner_subject == scope.subject,
            visit_writable(scope, customer),
        )
        with self._connection() as connection:
            seen = connection.execute(
                select(VisitRow.customer_id).where(*writable)
            ).scalar_one_or_none()
            if seen is None:
                return None
            connection.execute(
                select(CustomerRow.id)
                .where(CustomerRow.id == seen)
                .with_for_update(read=True, key_share=True)
            )
            customer_id = connection.execute(
                select(VisitRow.customer_id).where(*writable)
            ).scalar_one_or_none()
            if customer_id is None:
                return None
            values = _values(note_id, customer_id, visit_id, author, draft)
            connection.execute(insert(NoteRow).values(**values))
            # Read back under the scope that selected the visit, whatever owner its customer has.
            row = connection.execute(
                _shown(scope, through_visit=True).where(NoteRow.id == note_id)
            ).first()
            if row is None:
                # The row this transaction inserted, read back under the same scope; raised
                # before the commit, so leaving the block rolls the insert back.
                raise RuntimeError("a written note could not be read back")
            connection.commit()
        return _note(row)

    def create_on_customer(
        self,
        scope: VisibilityScope,
        author: AuthoredBy,
        customer_id: uuid.UUID,
        draft: NoteDraft,
    ) -> Note | None:
        """A customer-level note on the customer the visibility scope selects; `None`, storing
        nothing, when it selects none. An archived customer takes a note (G-5 A). The customer is
        selected and locked `FOR KEY SHARE` in one statement, so a reassignment holding it makes
        the statement wait and PostgreSQL judges the scope again on the committed row (Reviewer
        R-01 of EKO-3-07)."""
        note_id = new_identifier()
        with self._connection() as connection:
            selected = connection.execute(
                select(CustomerRow.id)
                .where(CustomerRow.id == customer_id, _customer_visible(scope))
                .with_for_update(read=True, key_share=True)
            ).first()
            if selected is None:
                return None
            values = _values(note_id, customer_id, None, author, draft)
            connection.execute(insert(NoteRow).values(**values))
            found = _find(connection, scope, note_id)
            if found is None:
                # Raised before the commit, so leaving the block rolls the insert back.
                raise RuntimeError("a written note could not be read back")
            connection.commit()
        return found

    def find_for_visit(self, scope: VisibilityScope, visit_id: uuid.UUID) -> list[Note] | None:
        """The notes of a visit the scope may read (ADR-0003-C42), each under the note scope, so a
        note on another owner's customer is not listed; `None` when the visit is not readable."""
        with self._connection() as connection:
            visible = connection.execute(
                select(VisitRow.id).where(VisitRow.id == visit_id, visit_visible(scope))
            ).first()
            if visible is None:
                return None
            statement = _listed(scope, NoteRow.visit_id == visit_id)
            return [_note(row) for row in connection.execute(statement).all()]

    def find_for_customer(
        self, scope: VisibilityScope, customer_id: uuid.UUID
    ) -> list[Note] | None:
        """Every note of a customer the scope may read, visit notes and customer-level notes of
        every author; `None` when the customer is not readable."""
        with self._connection() as connection:
            visible = connection.execute(
                select(CustomerRow.id).where(
                    CustomerRow.id == customer_id, _customer_visible(scope)
                )
            ).first()
            if visible is None:
                return None
            statement = _listed(scope, NoteRow.customer_id == customer_id)
            return [_note(row) for row in connection.execute(statement).all()]

    def edit(
        self, scope: VisibilityScope, author: AuthoredBy, note_id: uuid.UUID, text: str
    ) -> Note | NotEdited:
        """The note's text, written by one `UPDATE` that selects the note by identifier under the
        customer's scope and its author together (ADR-0003-C46 as restated by EKO-3-07): a note the
        caller reads only as its author on its own visit is not written. Nothing but the text is
        written. `NOT_AUTHOR` for a note inside the note scope that this rule refuses. The note's
        customer is locked first, as for an action's edit (ADR-0003-C54), so a reassignment in
        flight is waited for and one that comes second waits for this commit (#307)."""
        with self._connection() as connection:
            # The customer is found by identifier alone only to pick the row to lock; the scoped
            # statement below, started after the lock, decides the answer.
            customer_id = connection.execute(
                select(NoteRow.customer_id).where(NoteRow.id == note_id)
            ).scalar_one_or_none()
            if customer_id is not None:
                connection.execute(
                    select(CustomerRow.id)
                    .where(CustomerRow.id == customer_id)
                    .with_for_update(read=True, key_share=True)
                )
            in_scope = exists().where(
                CustomerRow.id == NoteRow.customer_id, _customer_visible(scope)
            )
            written = connection.execute(
                update(NoteRow)
                .where(
                    NoteRow.id == note_id,
                    NoteRow.author_subject == author.subject,
                    in_scope,
                )
                .values(text=text)
                .returning(NoteRow.id)
            ).scalar_one_or_none()
            if written is None:
                # Asked under the same scope: a note outside it is missing whoever wrote it.
                if _find(connection, scope, note_id) is None:
                    return NotEdited.MISSING
                return NotEdited.NOT_AUTHOR
            found = _find(connection, scope, written)
            if found is None:
                # Raised before the commit, so leaving the block rolls the edit back.
                raise RuntimeError("an edited note could not be read back")
            connection.commit()
        return found
