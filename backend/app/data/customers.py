"""Customers and their contacts in PostgreSQL: the only module that reads or writes the owned
tables (ADR-0003 addendum of EKO-3-01, section 2; ADR-0003-C35).

Every function here takes the caller's scope as a required argument and applies it in the
statement that selects or writes the rows, so a customer outside the scope is never loaded and
"not visible" and "missing" are the same `None`. A create is one transaction: the customer and
all its contacts are written together or not at all. Identifiers are UUIDv4 values generated
here, never by a database sequence (ADR-0005-C17).

A change (EKO-3-05: edit, archive, restore) is one transaction too, and its `UPDATE` carries the
scope, the identifier and the state the change needs, so the state is judged on the row the
scoped statement locks: a change never lands on a customer whose state changed before the write
(ADR-0003 addendum draft of EKO-3-05, Q-3 A). Contacts are replaced only through the identifier
that scoped `UPDATE` returned. No change writes `owner_subject` or `dataset_key`, and only
archive and restore write `archived_at` (ADR-0003-C41, D-8 Y-2 A); only a reassignment writes
`owner_subject`. An archive that moves a customer to archived cancels its Planned visits and open
actions in that same transaction, through the statements `app.data.visits` and `app.data.actions`
build (EKO-4-06, ADR-0003-C51).

A reassignment (EKO-3-07; the addendum's ADR-0003-C52) is one transaction held here: the target is
judged by the staff display-name copy in it, the named customers are locked under the caller's
scope in ascending identifier order, then their future visits, their open actions and the
customers themselves are written, and the moved visits' event records and jobs are last. The visit
and action statements come from their own modules and run on this connection; a failure of any
statement leaves every row and mark as it was.

A taken NIP is decided by the database's unique constraint on `nip`, never by a read before the
insert or the update (ADR-0002 *NIP uniqueness*; gate 1 of EKO-3-03; ADR-0003-C40): its
violation, told apart by the constraint's name, becomes `NipTaken`, which carries no value. The
driver's message names the NIP, so it is never read or written anywhere.

Since EKO-5-02, a store built with a `CalendarQueue` queues, in the same transaction and after the
owned rows, the calendar jobs a change needs: an archive a deletion for each visit it cancelled,
an edit an update for each open visit of the customer whose event the change alters (its name,
address or primary phone, Q-1 A); a NIP, e-mail or contact-note change queues nothing.

The likely duplicates of a saved customer (EKO-3-09, CUS-7) are read after its save committed,
in a transaction of their own, under the caller's visibility scope, and only their identifiers
and the rules they matched are returned. Equality is decided in that one statement on the stored
values (ADR-0002 addendum draft of EKO-3-09, A-4 B): a phone byte-wise on its E.164 form; an
e-mail, a name and a town folded on both sides as the search folds them. Every value is a bind
parameter. Whether an edited customer already held a value is judged by the edit's own scoped
statements, before the values are replaced, by the same rule (G-5 A, G-12 A).
"""

import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime

import psycopg
from sqlalchemy import (
    ColumnElement,
    Connection,
    Select,
    SQLColumnExpression,
    Text,
    and_,
    bindparam,
    delete,
    exists,
    false,
    func,
    insert,
    literal,
    literal_column,
    or_,
    select,
    true,
    update,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.data import actions, calendar_events, visits
from app.data.calendar_events import CalendarQueue
from app.data.database import Database
from app.data.models import NIP_UNIQUE, CustomerContactRow, CustomerRow
from app.data.sessions import StorageUnavailable
from app.data.staff import accepts_target
from app.domain.calendar_events import JobKind, event_fields
from app.domain.customers import (
    Address,
    Archiver,
    Contact,
    ContactKind,
    Customer,
    CustomerDraft,
    CustomerSearch,
    CustomerSummary,
    Edited,
    HeldValues,
    LikelyDuplicate,
    MatchRule,
    NipTaken,
    NotReassigned,
    Reassignment,
    StateFilter,
    TaxId,
    Unchanged,
)
from app.domain.ownership import AllRecords, OwnedBy, VisibilityScope

logger = logging.getLogger(__name__)


def new_identifier() -> uuid.UUID:
    """A random (version 4) identifier: no state a restore could rewind."""
    return uuid.uuid4()


# The customer's own columns at the head of a `find` row; the contact's follow.
CUSTOMER_COLUMNS = 11


# ADR-0002 addendum of EKO-3-04: case is ignored by the builtin provider's folding, the same for
# every searched column whatever its own collation, never by ICU.
FOLDING_COLLATION = "pg_unicode_fast"
LIKE_ESCAPE = "\\"


def _folded(value: SQLColumnExpression[str | None]) -> ColumnElement[str]:
    return func.casefold(value.collate(FOLDING_COLLATION), type_=Text)


def _contains(
    value: SQLColumnExpression[str | None], pattern: SQLColumnExpression[str]
) -> ColumnElement[bool]:
    """A NULL value (a customer with no town) is no match, never an error."""
    return _folded(value).like(_folded(pattern), escape=LIKE_ESCAPE)


def like_pattern(term: str) -> str:
    """`term` anywhere, every pattern character in it taken literally."""
    for special in (LIKE_ESCAPE, "%", "_"):
        term = term.replace(special, LIKE_ESCAPE + special)
    return f"%{term}%"


# PostgreSQL 18's `RETURNING old.…`: the edited row's values as they were before its `UPDATE`.
HELD_NAME = literal_column("old.name", Text)
HELD_TOWN = literal_column("old.town", Text)
HELD_STREET = literal_column("old.street", Text)
HELD_POSTAL_CODE = literal_column("old.postal_code", Text)
HELD_COUNTRY = literal_column("old.country", Text)
# The order of the rule columns after the identifier in a likely-duplicates row.
MATCH_RULES = (MatchRule.PHONE, MatchRule.EMAIL, MatchRule.NAME_AND_TOWN)
# Phones are compared byte-wise; e-mails ignoring case (EKO-3-09 G-2 A).
CONTACT_FOLDING = {ContactKind.PHONE: False, ContactKind.EMAIL: True}


def _key(value: SQLColumnExpression[str], fold: bool) -> SQLColumnExpression[str]:
    return _folded(value) if fold else value


def _same_contact(
    value: SQLColumnExpression[str], kind: SQLColumnExpression[str], contact: Contact
) -> ColumnElement[bool]:
    """A stored contact equal to `contact` by the CUS-7 rule of its kind: the one rule both the
    match and the "already held" judgement use (G-12 A)."""
    fold = CONTACT_FOLDING[contact.kind]
    return and_(
        kind == contact.kind.value, _key(value, fold) == _key(literal(contact.value, Text), fold)
    )


def _same_place(
    name: SQLColumnExpression[str | None],
    town: SQLColumnExpression[str | None],
    sent_name: str,
    sent_town: str,
) -> ColumnElement[bool]:
    """A stored name and town equal to the sent ones once folded; NULL, so no match, for a
    stored customer without a town."""
    return and_(
        _folded(name) == _folded(literal(sent_name, Text)),
        _folded(town) == _folded(literal(sent_town, Text)),
    )


def _held_place(draft: CustomerDraft) -> ColumnElement[bool]:
    """In an edit's `RETURNING`: whether the row held the draft's name and town before it (G-5
    A); NULL, read as not held, when either town is absent."""
    if draft.address.town is None:
        return false()
    return _same_place(HELD_NAME, HELD_TOWN, draft.name, draft.address.town)


def _held_contacts(
    scope: VisibilityScope, customer_id: uuid.UUID, contacts: Sequence[Contact]
) -> Select[tuple[bool, ...]]:
    """One boolean per contact: whether the customer, as it is before its contacts are replaced,
    holds it. Booleans only, so no stored value is read out (G-5 A)."""
    return select(
        *(
            exists().where(
                CustomerContactRow.customer_id == CustomerRow.id,
                CustomerRow.id == customer_id,
                _visible(scope),
                _same_contact(CustomerContactRow.value, CustomerContactRow.kind, contact),
            )
            for contact in contacts
        )
    )


def _likely_duplicates(
    scope: VisibilityScope, saved: Customer, held: HeldValues | None
) -> Select[tuple[uuid.UUID, bool, bool, bool]] | None:
    """One statement: every other customer in the scope matching `saved` on a rule, archived
    ones included (G-1 A), with one boolean per rule; a value `held` marks as already held is
    left out (G-5 A). None when no rule can match."""
    kept = (False,) * len(saved.contacts) if held is None else held.contacts
    new = [contact for contact, was in zip(saved.contacts, kept, strict=True) if not was]
    contact_rules: list[ColumnElement[bool]] = []
    for kind in CONTACT_FOLDING:
        sent = [contact for contact in new if contact.kind is kind]
        contact_rules.append(
            exists().where(
                CustomerContactRow.customer_id == CustomerRow.id,
                or_(
                    *(
                        _same_contact(CustomerContactRow.value, CustomerContactRow.kind, c)
                        for c in sent
                    )
                ),
            )
            if sent
            else false()
        )
    town = saved.address.town
    place_held = held is not None and held.name_and_town
    if (town is None or place_held) and not new:
        return None
    phone, email = contact_rules
    named = (
        false()
        if town is None or place_held
        else _same_place(CustomerRow.name, CustomerRow.town, saved.name, town)
    )
    return (
        select(
            CustomerRow.id,
            phone.label(MatchRule.PHONE.value),
            email.label(MatchRule.EMAIL.value),
            named.label(MatchRule.NAME_AND_TOWN.value),
        )
        .where(_visible(scope), CustomerRow.id != saved.id, or_(phone, email, named))
        .order_by(CustomerRow.id)
    )


def _visible(scope: VisibilityScope) -> ColumnElement[bool]:
    if isinstance(scope, AllRecords):
        return true()
    return CustomerRow.owner_subject == scope.subject


# The stored state as the answers carry it: NULL is active (revision 0009, Q-4 B).
ARCHIVED = CustomerRow.archived_at.is_not(None)
# The list's state condition, joined to the scope's by AND; `both` drops only this one.
STATE_CONDITIONS: dict[StateFilter, ColumnElement[bool]] = {
    StateFilter.ACTIVE: CustomerRow.archived_at.is_(None),
    StateFilter.ARCHIVED: ARCHIVED,
    StateFilter.BOTH: true(),
}


def _draft_columns(draft: CustomerDraft) -> dict[str, str | None]:
    """The columns a customer request states: never the owner, the dataset key or the archived
    state, so an edit built from them leaves those three as stored (ADR-0003-C41)."""
    return {
        "name": draft.name,
        "country": draft.country,
        "street": draft.address.street,
        "postal_code": draft.address.postal_code,
        "town": draft.address.town,
        "voivodeship": draft.address.voivodeship,
        "county": draft.address.county,
        "nip": draft.tax_id.nip,
        "foreign_tax_id": draft.tax_id.foreign,
    }


def _contact_rows(customer_id: uuid.UUID, contacts: Sequence[Contact]) -> list[dict[str, object]]:
    """The contact rows of one customer in the order given, each with a new identifier."""
    return [
        {
            "id": new_identifier(),
            "customer_id": customer_id,
            "position": position,
            "kind": contact.kind.value,
            "value": contact.value,
            "note": contact.note,
            "is_primary": contact.primary,
        }
        for position, contact in enumerate(contacts)
    ]


def _find(
    connection: Connection, scope: VisibilityScope, customer_id: uuid.UUID
) -> Customer | None:
    """One statement: the customer by identifier and scope, with its contacts in order."""
    statement = (
        select(
            CustomerRow.id,
            CustomerRow.name,
            CustomerRow.country,
            CustomerRow.street,
            CustomerRow.postal_code,
            CustomerRow.town,
            CustomerRow.voivodeship,
            CustomerRow.county,
            CustomerRow.nip,
            CustomerRow.foreign_tax_id,
            ARCHIVED,
            CustomerContactRow.kind,
            CustomerContactRow.value,
            CustomerContactRow.note,
            CustomerContactRow.is_primary,
        )
        .outerjoin(CustomerContactRow, CustomerContactRow.customer_id == CustomerRow.id)
        .where(CustomerRow.id == customer_id, _visible(scope))
        .order_by(CustomerContactRow.position)
    )
    rows = connection.execute(statement).all()
    if not rows:
        return None
    found_id, name, country, *place, nip, foreign, archived = rows[0][:CUSTOMER_COLUMNS]
    contacts = tuple(
        Contact(ContactKind(kind), value, note, primary)
        for kind, value, note, primary in (row[CUSTOMER_COLUMNS:] for row in rows)
        if kind is not None
    )
    return Customer(
        found_id, name, country, contacts, Address(*place), TaxId(nip, foreign), archived=archived
    )


def _unchanged(connection: Connection, scope: VisibilityScope, customer_id: uuid.UUID) -> Unchanged:
    """Why a scoped `UPDATE` wrote nothing, asked under the same scope: a customer outside it is
    missing whatever its state (scope before state)."""
    inside = connection.execute(
        select(CustomerRow.id).where(CustomerRow.id == customer_id, _visible(scope))
    ).first()
    # Inside the scope, the row failed only the state condition: it was archived when written.
    return Unchanged.MISSING if inside is None else Unchanged.ARCHIVED


def _is_nip_taken(error: IntegrityError) -> bool:
    """Whether the violated constraint is the one on `nip`, from the driver's diagnostic field:
    SQLSTATE 23505 alone is not enough, the contact table's one-primary index raises it too."""
    cause = error.orig
    return (
        isinstance(cause, psycopg.errors.UniqueViolation)
        and cause.diag.constraint_name == NIP_UNIQUE
    )


def _nip_holder(
    connection: Connection, scope: VisibilityScope, nip: str | None
) -> uuid.UUID | None:
    """The identifier, and nothing else, of the customer in the scope holding `nip`. Read
    on the connection the refused write held, once that write is rolled back: the read is a
    transaction of its own and sees the committed customer (gate 1 of EKO-3-03, A-3 A), and
    no second connection is needed (#255)."""
    if nip is None:
        return None
    return connection.execute(
        select(CustomerRow.id).where(CustomerRow.nip == nip, _visible(scope))
    ).scalar_one_or_none()


def _row(customer_id: uuid.UUID, scope: OwnedBy, draft: CustomerDraft) -> dict[str, object]:
    """The customer's own columns for a new row owned by the scope's subject."""
    return {
        "id": customer_id,
        "name": draft.name,
        "country": draft.country,
        "owner_subject": scope.subject,
        "street": draft.address.street,
        "postal_code": draft.address.postal_code,
        "town": draft.address.town,
        "voivodeship": draft.address.voivodeship,
        "county": draft.address.county,
        "nip": draft.tax_id.nip,
        "foreign_tax_id": draft.tax_id.foreign,
    }


def _insert_contacts(
    connection: Connection, scope: OwnedBy, customer_id: uuid.UUID, draft: CustomerDraft
) -> None:
    """The draft's contacts in the order given, in the transaction that just wrote their customer
    under `scope` (ADR-0003-C35: a contact is reached only through its customer)."""
    if not draft.contacts:
        return
    connection.execute(insert(CustomerContactRow), _contact_rows(customer_id, draft.contacts))


def _primary_phone(scope: VisibilityScope, customer_id: uuid.UUID) -> Select[tuple[str]]:
    """The customer's primary contact's value when it is a phone, under the scope."""
    return select(CustomerContactRow.value).where(
        CustomerContactRow.customer_id == customer_id,
        CustomerContactRow.is_primary.is_(True),
        CustomerContactRow.kind == ContactKind.PHONE.value,
        exists().where(CustomerRow.id == CustomerContactRow.customer_id, _visible(scope)),
    )


def _drafted_phone(draft: CustomerDraft) -> str | None:
    for contact in draft.contacts:
        if contact.primary:
            return contact.value if contact.kind is ContactKind.PHONE else None
    return None


class CustomerStore:
    def __init__(self, database: Database, calendar: CalendarQueue | None = None) -> None:
        self._engine = database.engine
        # None for a store that queues no calendar job (the operator seed, the backup checks).
        self._calendar = calendar

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters, here personal data.
            logger.warning("customer storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    def create(
        self, scope: OwnedBy, draft: CustomerDraft, reference: VisibilityScope | None = None
    ) -> Customer:
        """The customer, owned by the scope's subject, and its contacts in the order given. A NIP
        another customer holds is `NipTaken`, naming that customer only under `reference`."""
        customer_id = new_identifier()
        with self._connection() as connection:
            try:
                connection.execute(insert(CustomerRow).values(_row(customer_id, scope, draft)))
            except IntegrityError as error:
                if _is_nip_taken(error):
                    connection.rollback()
                    if reference is None:
                        raise NipTaken from None
                    raise NipTaken(_nip_holder(connection, reference, draft.tax_id.nip)) from None
                raise
            _insert_contacts(connection, scope, customer_id, draft)
            connection.commit()
        return Customer(
            customer_id,
            draft.name,
            draft.country,
            draft.contacts,
            draft.address,
            draft.tax_id,
            archived=False,
        )

    def load(self, scope: OwnedBy, dataset_key: str, draft: CustomerDraft) -> bool:
        """A record of the operator seed's dataset, as `create` stores it plus its dataset key;
        False, with nothing written, when a customer with that key is already stored.

        The key's unique index decides in the insert itself, never a read before it, so a
        record already loaded is skipped whoever owns it (EKO-3-06 A-2 A, G-5 A). A NIP another
        customer holds is `NipTaken`, as for `create`; the holder is never looked up.
        """
        customer_id = new_identifier()
        statement = (
            postgresql.insert(CustomerRow)
            .values({**_row(customer_id, scope, draft), "dataset_key": dataset_key})
            .on_conflict_do_nothing(index_elements=[CustomerRow.dataset_key])
            .returning(CustomerRow.id)
        )
        with self._connection() as connection:
            try:
                added = connection.execute(statement).scalar_one_or_none()
            except IntegrityError as error:
                if _is_nip_taken(error):
                    raise NipTaken from None
                raise
            if added is None:
                return False
            _insert_contacts(connection, scope, customer_id, draft)
            connection.commit()
        return True

    def find(self, scope: VisibilityScope, customer_id: uuid.UUID) -> Customer | None:
        """The customer by identifier and scope, with its contacts in order."""
        with self._connection() as connection:
            return _find(connection, scope, customer_id)

    def edit(
        self,
        scope: VisibilityScope,
        customer_id: uuid.UUID,
        draft: CustomerDraft,
        now: datetime | None = None,
        reference: VisibilityScope | None = None,
    ) -> Edited | Unchanged:
        """The whole customer as `draft` states it, its contacts replaced in the order given, in
        one transaction (G-5 A, G-6 A); only an active customer is edited (G-4 A). The owner is
        the stored one: the `UPDATE` does not name it. A NIP another customer holds is refused
        by the constraint on that `UPDATE`, as on create (C40), and named only under
        `reference`; the target keeps its own.

        Which of the draft's values the customer already held is judged in this transaction,
        under the scope, before they are replaced: by that `UPDATE`'s own `RETURNING` for the
        name and town, and by one read before its contacts are deleted. Only booleans come back,
        never a stored value (EKO-3-09 G-5 A). With a calendar queue, what the customer's events
        held is read the same way, and only the open visits whose event it alters get an update
        (EKO-5-02, Q-1 A)."""
        if self._calendar is not None and (now is None or now.utcoffset() is None):
            raise ValueError("a change that queues a calendar job needs its instant")
        with self._connection() as connection:
            try:
                written = connection.execute(
                    update(CustomerRow)
                    .where(
                        CustomerRow.id == customer_id,
                        _visible(scope),
                        CustomerRow.archived_at.is_(None),
                    )
                    .values(**_draft_columns(draft))
                    .returning(
                        CustomerRow.id,
                        _held_place(draft),
                        HELD_NAME,
                        HELD_STREET,
                        HELD_POSTAL_CODE,
                        HELD_TOWN,
                        HELD_COUNTRY,
                    )
                ).one_or_none()
            except IntegrityError as error:
                # Reached only by a row the scope and the state let through (ADR-0003-C40);
                # the refusal rolls the edit back, its contacts untouched.
                if _is_nip_taken(error):
                    connection.rollback()
                    if reference is None:
                        raise NipTaken from None
                    raise NipTaken(_nip_holder(connection, reference, draft.tax_id.nip)) from None
                raise
            if written is None:
                return _unchanged(connection, scope, customer_id)
            written_id, place_held, *before = written
            old_phone = connection.execute(_primary_phone(scope, written_id)).scalar_one_or_none()
            held_contacts: tuple[bool, ...] = ()
            if draft.contacts:
                statement = _held_contacts(scope, written_id, draft.contacts)
                held_contacts = tuple(connection.execute(statement).one())
            connection.execute(
                delete(CustomerContactRow).where(CustomerContactRow.customer_id == written_id)
            )
            if draft.contacts:
                rows = _contact_rows(written_id, draft.contacts)
                connection.execute(insert(CustomerContactRow), rows)
            if self._calendar is not None and now is not None:
                self._queue_updates(connection, scope, written_id, draft, before, old_phone, now)
            found = _find(connection, scope, written_id)
            if found is None:
                # The row the scoped UPDATE wrote, read back under the same scope; raised before
                # the commit, so leaving the block rolls the edit back.
                raise RuntimeError("an edited customer could not be read back")
            connection.commit()
        return Edited(found, HeldValues(place_held is True, held_contacts))

    def _queue_updates(
        self,
        connection: Connection,
        scope: VisibilityScope,
        customer_id: uuid.UUID,
        draft: CustomerDraft,
        before: list[str | None],
        old_phone: str | None,
        now: datetime,
    ) -> None:
        """An update for each open visit of the customer whose event the edit alters; the times
        are the visit's own, unchanged by a customer edit, so only the other fields compare."""
        name, street, postal_code, town, country = before
        old_address = Address(street=street, postal_code=postal_code, town=town)
        new_phone = _drafted_phone(draft)
        changed = []
        for visit_id, own_address in visits.open_visits_of(connection, scope, customer_id, now):
            old = event_fields(str(name), own_address, old_address, str(country), old_phone,
                               now, now)  # fmt: skip
            new = event_fields(draft.name, own_address, draft.address, draft.country, new_phone,
                               now, now)  # fmt: skip
            if old != new:
                changed.append(visit_id)
        calendar_events.queue_jobs(connection, changed, JobKind.UPDATE, now)

    def likely_duplicates(
        self, scope: VisibilityScope, saved: Customer, held: HeldValues | None
    ) -> tuple[LikelyDuplicate, ...]:
        """The other customers in the scope that `saved` probably duplicates (CUS-7): each one's
        identifier once, with the rules it matched, and nothing else of it. Read after the save
        committed, in a transaction of its own, so a refusal of this statement cannot reach the
        save; it writes nothing. `held` is an edited customer's values before its edit."""
        statement = _likely_duplicates(scope, saved, held)
        if statement is None:
            return ()
        with self._connection() as connection:
            rows = connection.execute(statement).all()
        found = []
        for found_id, *hits in rows:
            matched = tuple(rule for rule, hit in zip(MATCH_RULES, hits, strict=True) if hit)
            found.append(LikelyDuplicate(found_id, matched))
        return tuple(found)

    def archive(
        self, scope: VisibilityScope, customer_id: uuid.UUID, at: datetime, archiver: Archiver
    ) -> Customer | None:
        """The customer archived at `at`. One already archived keeps its row, its instant
        included, so a repeat changes nothing (K-04); nothing else of the row is written.

        Only when this call's scoped `UPDATE` moved the customer from active to archived, judged
        by the row it returned, are its Planned visits and open actions cancelled, with a status
        change by `archiver` at `at` for each action, in the same transaction as the archived
        state and its read-back (EKO-4-06, ADR-0003-C51): a failure of any statement leaves all
        of it unwritten, and a repeat or a refused archive writes no visit, action or history.
        Locks follow C51's order: the customer row, its visits, its actions, then the history."""
        if at.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        with self._connection() as connection:
            moved: uuid.UUID | None = connection.execute(
                update(CustomerRow)
                .where(
                    CustomerRow.id == customer_id,
                    _visible(scope),
                    CustomerRow.archived_at.is_(None),
                )
                .values(archived_at=at)
                .returning(CustomerRow.id)
            ).scalar_one_or_none()
            if moved is not None:
                cancelled = visits.cancel_on_archive(connection, scope, moved, at)
                actions.cancel_on_archive(connection, scope, moved, archiver, at)
                if self._calendar is not None:
                    # Last, after the history rows: the lock order of ADR-0003-C51.
                    calendar_events.queue_jobs(connection, cancelled, JobKind.DELETE, at)
            found = _find(connection, scope, customer_id)
            if found is None and moved is not None:
                # Raised before the commit: the archive and its effects are rolled back.
                raise RuntimeError("an archived customer could not be read back")
            connection.commit()
        return found

    def restore(self, scope: VisibilityScope, customer_id: uuid.UUID) -> Customer | None:
        """The customer active again. One already active keeps its row, so a repeat changes
        nothing (K-04); nothing else of the row is written."""
        with self._connection() as connection:
            restored: uuid.UUID | None = connection.execute(
                update(CustomerRow)
                .where(
                    CustomerRow.id == customer_id,
                    _visible(scope),
                    CustomerRow.archived_at.is_not(None),
                )
                .values(archived_at=None)
                .returning(CustomerRow.id)
            ).scalar_one_or_none()
            found = _find(connection, scope, customer_id)
            if found is None and restored is not None:
                # Raised before the commit, so leaving the block rolls the restore back.
                raise RuntimeError("a restored customer could not be read back")
            connection.commit()
        return found

    def reassign(
        self, scope: VisibilityScope, reassignment: Reassignment, now: datetime
    ) -> NotReassigned | None:
        """The named customers, their future visits and their open actions owned by the target,
        and the calendar event of each moved visit queued to leave the previous owner's calendar
        and appear in the target's (EKO-5-06), in one transaction; `None` when done.
        Judged in the order the addendum fixes, each refusal leaving everything as it was: the
        target's copy (`TARGET`), then every named customer under the scope (`MISSING`). A
        customer the target already owns is not written (G-3 A); an archived one is moved and
        stays archived (C-1 A)."""
        if now.utcoffset() is None:
            raise ValueError("an instant needs its offset")
        if self._calendar is None:
            raise ValueError("a reassignment moves calendar events and needs the calendar queue")
        target = reassignment.target
        with self._connection() as connection:
            if not accepts_target(connection, target):
                return NotReassigned.TARGET
            # The lock order shared with an archive (EKO-4-06 draft C51): customers first, among
            # themselves by identifier, so two overlapping reassignments cannot deadlock.
            locked = connection.execute(
                select(CustomerRow.id, CustomerRow.owner_subject)
                .where(CustomerRow.id.in_(reassignment.customer_ids), _visible(scope))
                .order_by(CustomerRow.id)
                .with_for_update()
            ).all()
            if len(locked) != len(reassignment.customer_ids):
                return NotReassigned.MISSING
            moving = [customer_id for customer_id, owner in locked if owner != target]
            if not moving:
                return None
            moved_visits = visits.reassign_future_visits(connection, scope, moving, target, now)
            actions.reassign_open_actions(connection, scope, moving, target)
            connection.execute(
                update(CustomerRow)
                .where(CustomerRow.id.in_(moving), _visible(scope))
                .values(owner_subject=target)
            )
            calendar_events.move_events(connection, self._calendar, moved_visits, target, now)
            connection.commit()
        return None

    def find_all(self, scope: VisibilityScope, search: CustomerSearch) -> list[CustomerSummary]:
        """Every customer in the scope that the search selects, in one statement: the owner
        filter, the term and the state only add conditions to the scope's, joined by AND
        (ADR-0003 addenda of EKO-3-04 and EKO-3-05). The term matches the name, the town or a
        contact value, never a note. Ordered by identifier only so the answer is stable."""
        statement = (
            select(CustomerRow.id, CustomerRow.name, CustomerRow.country, ARCHIVED)
            .where(_visible(scope), STATE_CONDITIONS[search.state])
            .order_by(CustomerRow.id)
        )
        if search.owner is not None:
            statement = statement.where(CustomerRow.owner_subject == search.owner)
        if search.term is not None:
            pattern = bindparam("pattern", like_pattern(search.term), type_=Text)
            contact = (
                exists()
                .where(CustomerContactRow.customer_id == CustomerRow.id)
                .where(_contains(CustomerContactRow.value, pattern))
            )
            statement = statement.where(
                or_(
                    _contains(CustomerRow.name, pattern),
                    _contains(CustomerRow.town, pattern),
                    contact,
                )
            )
        with self._connection() as connection:
            return [CustomerSummary(*row) for row in connection.execute(statement).all()]
