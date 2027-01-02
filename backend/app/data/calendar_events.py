"""Event records, visit jobs and the Unsynchronised flag in PostgreSQL (EKO-5-02; ADR-0006
*Background work*, *Retry of Unsynchronised visits*; the EKO-5-02 addendum draft, sections 1 to 5,
7 to 9).

Neither the event record table nor the flag table is an owned table (Q-A2 A, ADR-0003-C55). Two
kinds of function live here:

- the queueing functions, run by `app.data.visits` and `app.data.customers` on the connection of
  the visit change's own transaction, after its owned rows (the lock order of ADR-0003-C51): they
  write the event record before the first attempt and the visit's jobs, never read a visit or a
  customer, and never commit;
- the worker's `CalendarEventStore`, which serves no request. Three of its functions read the visit
  and its customer by the visit a job's event record names, and are on the closed calendar-sync
  read list (ADR-0003-C35 as restated, Q-A1 A): `read_sync_visit`, `end_stopped_jobs` and
  `queue_unmirrored_visits`. They take no scope, write no owned row, and are reached only from the
  worker's job code (`app.services.calendar_sync`). Since EKO-5-03 the list holds three more (the
  EKO-5-03 addendum draft, section 9, Q-A7 A), reached only from the worker's job code
  (`app.services.calendar_sync`, `app.services.calendar_poll`): `read_owner_events`, by one
  owner's subject, reads no customer value; `apply_provider_times` and `record_awaiting_decision`,
  by one visit's identifier, under that visit's row lock and only while it is Planned, each write
  only the visit columns they name, with the event record's in the same transaction. EKO-4-11 adds
  `create_sent`, by one visit's identifier: it judges the customer under its row lock before a
  create is sent, and writes the event record only.

A job names its event record by identifier and holds its retry schedule, never a customer value,
event content or a provider message. A visit's jobs are ordered by `position`, computed under the
event record's lock; a job is taken only when no earlier job of its record is left. Every write of
the worker is its own short transaction; none stays open while the provider is called. Nothing
here logs a row value.
"""

import logging
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import (
    ColumnElement,
    Connection,
    Exists,
    SQLColumnExpression,
    and_,
    case,
    delete,
    exists,
    func,
    insert,
    not_,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import aliased

from app.data.database import Database
from app.data.models import (
    BackgroundJobRow,
    CalendarEventRow,
    CalendarLinkRow,
    CustomerContactRow,
    CustomerRow,
    VisitCalendarSyncRow,
    VisitCalendarTransferRow,
    VisitRow,
)
from app.data.sessions import StorageUnavailable
from app.domain.calendar_events import NOT_CONFIRMED_AFTER, EventState, JobKind, new_event_id
from app.domain.calendar_link import LinkState

logger = logging.getLogger(__name__)

VISIT_JOBS = tuple(kind.value for kind in JobKind)
# A job never attempted yet: a new change, or a suspended one now due (R-02).
_FIRST_ATTEMPT = BackgroundJobRow.attempts == 0
# A taken job stays out of other claims this long if its worker dies before it reports back:
# longer than any one job's calls together.
VISIT_LEASE = timedelta(minutes=5)
# A job due this long is taken before any newer change; with the 60-second bound B it leaves room
# for the poll and the slots (ADR-0006-C40, Q-A3 A).
AGED_AFTER = timedelta(seconds=30)
# Records a new update or deletion is queued for; one in "deleted" has nothing left to do.
_LIVE = (EventState.PENDING.value, EventState.CONFIRMED.value)
_REMOVABLE = (*_LIVE, EventState.REMOVAL_NOT_CARRIED_OUT.value)
# Records that hold an event the provider confirmed in the owner's calendar (C-3 A).
_CONFIRMED = (EventState.CONFIRMED.value, EventState.REMOVAL_NOT_CARRIED_OUT.value)


@dataclass(frozen=True)
class CalendarQueue:
    """What a visit change needs to queue its event's jobs: this environment's identifier."""

    environment: str

    def new_event_id(self, visit_id: uuid.UUID) -> str:
        return new_event_id(self.environment, visit_id)


# A deletion job, beside the job or the record a statement is about.
_Removal = aliased(BackgroundJobRow)


def _retired(record_id: SQLColumnExpression[uuid.UUID]) -> Exists:
    """A deletion of the record's event is queued: its visit was cancelled, or moved to another
    owner (EKO-5-06). Nothing else is sent for it, and a change of it in the calendar counts
    nowhere. The owner alone cannot tell: after A to B to A the old event's owner is the visit's."""
    return exists().where(
        _Removal.record_id == record_id,
        _Removal.kind == JobKind.DELETE.value,
        # Every visit job has one; named so that the partial index on the record serves this.
        _Removal.position.is_not(None),
    )


def _working_link(owner: SQLColumnExpression[str]) -> Exists:
    """A link of `owner` the worker may use: "linked", with its token."""
    return exists().where(
        CalendarLinkRow.owner_subject == owner,
        CalendarLinkRow.state == LinkState.LINKED.value,
        CalendarLinkRow.token.is_not(None),
    )


# Queueing, in the visit change's transaction ----------------------------------------------------


def record_create(
    connection: Connection, visit_id: uuid.UUID, owner: str, event_id: str, now: datetime
) -> None:
    """The event record of a new visit and its create job, before the first attempt (ADR-0006
    *The event record comes first*). Never commits."""
    _record_creates(connection, [(visit_id, event_id)], owner, now)


def _record_creates(
    connection: Connection, events: Sequence[tuple[uuid.UUID, str]], owner: str, now: datetime
) -> None:
    """One event record and create job per visit and its new event identifier."""
    if not events:
        return
    records = [(uuid.uuid4(), visit_id, event_id) for visit_id, event_id in events]
    connection.execute(
        insert(CalendarEventRow),
        [
            {
                "id": record_id,
                "visit_id": visit_id,
                "owner_subject": owner,
                "event_id": event_id,
                "state": EventState.PENDING.value,
                "created_at": now,
            }
            for record_id, visit_id, event_id in records
        ],
    )
    connection.execute(
        insert(BackgroundJobRow),
        [
            {
                "id": uuid.uuid4(),
                "kind": JobKind.CREATE.value,
                "record_id": record_id,
                "attempts": 0,
                "due_at": now,
                "created_at": now,
                "position": 1,
            }
            for record_id, _, _ in records
        ],
    )


def _append(connection: Connection, record_ids: Sequence[uuid.UUID], kind: JobKind,
            due_at: datetime, now: datetime) -> None:  # fmt: skip
    """One job of `kind` at the end of each record's queue; the records are already locked."""
    if not record_ids:
        return
    rows = connection.execute(
        select(BackgroundJobRow.record_id, func.max(BackgroundJobRow.position))
        .where(BackgroundJobRow.record_id.in_(record_ids))
        .group_by(BackgroundJobRow.record_id)
    ).all()
    last: dict[uuid.UUID, int] = {record_id: position or 0 for record_id, position in rows}
    # Positions restart at 1 once a record's queue is empty; order holds among the jobs left.
    connection.execute(
        insert(BackgroundJobRow),
        [
            {
                "id": uuid.uuid4(),
                "kind": kind.value,
                "record_id": record_id,
                "attempts": 0,
                "due_at": due_at,
                "created_at": now,
                "position": (last.get(record_id) or 0) + 1,
            }
            for record_id in record_ids
        ],
    )


def queue_jobs(
    connection: Connection, visit_ids: Sequence[uuid.UUID], kind: JobKind, now: datetime
) -> None:
    """A job of `kind` for each named visit that has an event record still due one: an update for
    a record pending or confirmed, a deletion also for a removal not carried out. A visit with no
    such record gets nothing. The records are locked, in identifier order, so two changes of one
    visit queue in the order they commit. Never commits."""
    if not visit_ids:
        return
    states = _REMOVABLE if kind is JobKind.DELETE else _LIVE
    records = list(
        connection.execute(
            select(CalendarEventRow.id)
            .where(CalendarEventRow.visit_id.in_(visit_ids), CalendarEventRow.state.in_(states))
            .order_by(CalendarEventRow.id)
            .with_for_update()
        ).scalars()
    )
    retired = _retired_among(connection, records)
    _append(connection, [r for r in records if r not in retired], kind, now, now)


def _retired_among(connection: Connection, record_ids: Sequence[uuid.UUID]) -> set[uuid.UUID]:
    """Which of these records have a deletion queued. A statement of its own, after the records
    are locked, so it sees what a transaction it waited for committed."""
    if not record_ids:
        return set()
    return set(
        connection.execute(
            select(BackgroundJobRow.record_id).where(
                BackgroundJobRow.record_id.in_(record_ids),
                BackgroundJobRow.kind == JobKind.DELETE.value,
                BackgroundJobRow.position.is_not(None),
            )
        ).scalars()
    )


def move_events(
    connection: Connection,
    calendar: CalendarQueue,
    visit_ids: Sequence[uuid.UUID],
    owner: str,
    now: datetime,
    *,
    cancelled: bool = False,
    ended: bool = False,
) -> None:
    """The events of visits now owned by `owner` (EKO-5-06; CUS-10, ADR-0006 *Reassignment*): an
    event recorded for anyone else is retired, and the visit gets a new record and create for
    `owner` under an identifier not used before. A visit whose last event was deleted in the
    calendar awaits its owner's decision and gets none; one never recorded gets its first.

    `cancelled` and `ended` are for the marks of earlier reassignments only: no create is queued,
    and a cancelled visit's own event is retired too. There a visit may be back with the owner
    whose calendar still holds its event; that event is brought up to date. Never commits."""
    if not visit_ids:
        return
    records = connection.execute(
        select(
            CalendarEventRow.id,
            CalendarEventRow.visit_id,
            CalendarEventRow.owner_subject,
            CalendarEventRow.state,
            CalendarEventRow.create_sent_at,
        )
        .where(CalendarEventRow.visit_id.in_(visit_ids))
        .order_by(CalendarEventRow.id)
        .with_for_update()
    ).all()
    retired = _retired_among(connection, [r.id for r in records])
    current = [r for r in records if r.state in _REMOVABLE and r.id not in retired]
    never_sent = {
        r.id
        for r in current
        if r.state == EventState.PENDING.value and r.create_sent_at is None
    }  # fmt: skip
    kept = [
        r
        for r in current
        if r.owner_subject == owner and not cancelled and not (ended and r.id in never_sent)
    ]
    stays = {r.id for r in kept}
    leaving = [r for r in current if r.id not in stays]

    # A create never handed to the provider left nothing to delete: its jobs go with it, so the
    # visit does not wait for a calendar that never held its event.
    unsent = never_sent - stays
    if unsent:
        # Locked in identifier order, as every other writer of a record's jobs.
        jobs = list(
            connection.execute(
                select(BackgroundJobRow.id)
                .where(BackgroundJobRow.record_id.in_(unsent))
                .order_by(BackgroundJobRow.id)
                .with_for_update()
            ).scalars()
        )
        connection.execute(delete(BackgroundJobRow).where(BackgroundJobRow.id.in_(jobs)))
        connection.execute(
            update(CalendarEventRow)
            .where(CalendarEventRow.id.in_(unsent))
            .values(state=EventState.DELETED.value)
        )
    _append(connection, [r.id for r in leaving if r.id not in unsent], JobKind.DELETE, now, now)
    _append(connection, [r.id for r in kept], JobKind.UPDATE, now, now)
    if cancelled or ended:
        # No job may be left to clear a flag the visit already has.
        for visit_id in sorted(visit_ids):
            _clear_flag(connection, visit_id)
        return
    recorded = {r.visit_id for r in records}
    left = {r.visit_id for r in leaving} - {r.visit_id for r in kept}
    _record_creates(
        connection,
        [(v, calendar.new_event_id(v)) for v in visit_ids if v in left or v not in recorded],
        owner,
        now,
    )


# The worker (no request) -----------------------------------------------------------------------


@dataclass(frozen=True)
class EventRecord:
    id: uuid.UUID
    visit_id: uuid.UUID
    owner_subject: str
    event_id: str
    state: EventState
    create_sent_at: datetime | None
    synced_starts_at: datetime | None
    synced_ends_at: datetime | None
    written_updated_at: datetime | None
    # The times an update is sending, until its outcome is recorded (R-01).
    sending_starts_at: datetime | None = None
    sending_ends_at: datetime | None = None


@dataclass(frozen=True)
class SyncVisit:
    """What a visit job reads of its visit and customer when it runs (the calendar-sync read
    list's stated set): never a NIP, an e-mail, a note, another phone or a region."""

    owner_subject: str
    starts_at: datetime
    ends_at: datetime
    own_address: str | None
    cancelled: bool
    customer_archived: bool
    name: str
    street: str | None
    postal_code: str | None
    town: str | None
    country: str
    primary_phone: str | None
    # A deletion of the record's event is queued (EKO-5-06).
    retired: bool


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    kind: JobKind
    record_id: uuid.UUID
    visit_id: uuid.UUID
    attempts: int
    owner_subject: str
    credential: bytes


_PrimaryPhone = aliased(CustomerContactRow)


@dataclass(frozen=True)
class SyncSeen:
    """What a poll or a job compared a change made in the provider against: the record's last
    synchronised times, the `updated` of the application's own last write and the times of an
    update in flight. A write applying the change goes ahead only while the record still holds
    them, so an update sent after the comparison read is never taken for the provider's change."""

    synced_starts_at: datetime | None
    synced_ends_at: datetime | None
    written_updated_at: datetime | None
    sending_starts_at: datetime | None
    sending_ends_at: datetime | None


@dataclass(frozen=True)
class TrackedEvent:
    """A confirmed event record of one owner and its visit, as a poll compares it (the by-owner
    read of the calendar-sync list, the EKO-5-03 addendum draft, section 9): no customer value."""

    record_id: uuid.UUID
    visit_id: uuid.UUID
    event_id: str
    synced_starts_at: datetime | None
    synced_ends_at: datetime | None
    written_updated_at: datetime | None
    sending_starts_at: datetime | None
    sending_ends_at: datetime | None
    starts_at: datetime
    ends_at: datetime
    cancelled: bool
    moved: bool
    awaiting_decision: bool
    # The visit is still owned by the record's owner and the event is not due for removal.
    takes_changes: bool

    @property
    def seen(self) -> SyncSeen:
        return SyncSeen(
            self.synced_starts_at, self.synced_ends_at, self.written_updated_at,
            self.sending_starts_at, self.sending_ends_at,
        )  # fmt: skip


@dataclass(frozen=True)
class ComparedRecord:
    """A record a relink comparison looks for in the listed calendar (EKO-5-05): its identifier,
    its visit's (the marker's other half) and the event's. No visit or customer value."""

    record_id: uuid.UUID
    visit_id: uuid.UUID
    event_id: str


class Applied(Enum):
    """What a write of a time change made in the provider did (the EKO-5-03 addendum draft,
    section 9)."""

    APPLIED = "applied"
    # The visit's pending change is as late as the provider's or later: the application wins.
    APPLICATION_WINS = "application_wins"
    # The visit is not Planned any more, or the record moved on since it was read.
    NOT_APPLIED = "not_applied"


class CalendarEventStore:
    def __init__(self, database: Database, environment: str) -> None:
        self._engine = database.engine
        self._queue = CalendarQueue(environment)

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters.
            logger.warning("calendar event storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    # The calendar-sync read list (ADR-0003-C35 as restated) -----------------------------------

    def read_sync_visit(self, record_id: uuid.UUID) -> tuple[EventRecord, SyncVisit] | None:
        """The event record and, by the visit it names, the visit's owner, times, own address and
        cancelled state, its customer's archived state, name, address and primary phone, and
        whether the event is due for removal. Reads only; None when the record is gone."""
        statement = (
            select(
                CalendarEventRow.id,
                CalendarEventRow.visit_id,
                CalendarEventRow.owner_subject,
                CalendarEventRow.event_id,
                CalendarEventRow.state,
                CalendarEventRow.create_sent_at,
                CalendarEventRow.synced_starts_at,
                CalendarEventRow.synced_ends_at,
                CalendarEventRow.written_updated_at,
                CalendarEventRow.sending_starts_at,
                CalendarEventRow.sending_ends_at,
                VisitRow.owner_subject,
                VisitRow.starts_at,
                VisitRow.ends_at,
                VisitRow.own_address,
                VisitRow.cancelled,
                CustomerRow.archived_at.is_not(None),
                CustomerRow.name,
                CustomerRow.street,
                CustomerRow.postal_code,
                CustomerRow.town,
                CustomerRow.country,
                _PrimaryPhone.value,
                _retired(CalendarEventRow.id),
            )
            .join(VisitRow, VisitRow.id == CalendarEventRow.visit_id)
            .join(CustomerRow, CustomerRow.id == VisitRow.customer_id)
            .outerjoin(
                _PrimaryPhone,
                and_(
                    _PrimaryPhone.customer_id == CustomerRow.id,
                    _PrimaryPhone.is_primary.is_(True),
                    _PrimaryPhone.kind == "phone",
                ),
            )
            .where(CalendarEventRow.id == record_id)
        )
        with self._connection() as connection:
            row = connection.execute(statement).first()
            connection.commit()
        if row is None:
            return None
        record = EventRecord(
            id=row[0],
            visit_id=row[1],
            owner_subject=row[2],
            event_id=row[3],
            state=EventState(row[4]),
            create_sent_at=row[5],
            synced_starts_at=row[6],
            synced_ends_at=row[7],
            written_updated_at=row[8],
            sending_starts_at=row[9],
            sending_ends_at=row[10],
        )
        return record, SyncVisit(*row[11:])

    def end_stopped_jobs(self) -> int:
        """Ends, unsent, every job of an event record whose visit is owned by another subject and
        whose deletion is not queued, and flags those visits (Q-A8 A, ADR-0006-C38). A
        reassignment leaves no such record since EKO-5-06: this is a guard. A record due for
        removal is left to its queue, so a deletion never overtakes a create in flight. The count
        of jobs ended."""
        stopped = (
            select(CalendarEventRow.id)
            .join(VisitRow, VisitRow.id == CalendarEventRow.visit_id)
            .where(
                VisitRow.owner_subject != CalendarEventRow.owner_subject,
                not_(_retired(CalendarEventRow.id)),
            )
        )
        with self._connection() as connection:
            # Locked in identifier order first, as `_end_job` and `resume_owner_jobs` lock, so a
            # job's end or a link never waits on this sweep in a cycle (R-02).
            taken = list(
                connection.execute(
                    select(BackgroundJobRow.id)
                    .where(
                        BackgroundJobRow.kind.in_(VISIT_JOBS),
                        BackgroundJobRow.record_id.in_(stopped),
                    )
                    .order_by(BackgroundJobRow.id)
                    .with_for_update()
                ).scalars()
            )
            ended = (
                connection.execute(
                    delete(BackgroundJobRow)
                    .where(BackgroundJobRow.id.in_(taken))
                    .returning(BackgroundJobRow.record_id)
                )
                .scalars()
                .all()
            )
            if ended:
                visits = (
                    connection.execute(
                        select(CalendarEventRow.visit_id).where(CalendarEventRow.id.in_(ended))
                    )
                    .scalars()
                    .all()
                )
                _set_flag(connection, visits, True)
            connection.commit()
        return len(ended)

    def move_marked_visits(self, now: datetime) -> int:
        """The events of the visits reassigned before EKO-5-06, marked and never moved (gate 1,
        decision 2 A): each as a reassignment moves them now, judged on the visit as it is, and
        its mark removed, in one transaction per visit. Idempotent: no mark is written any more.
        The count moved."""
        with self._connection() as connection:
            marked = list(
                connection.execute(
                    select(VisitCalendarTransferRow.visit_id).order_by(
                        VisitCalendarTransferRow.visit_id
                    )
                ).scalars()
            )
            connection.commit()
        for visit_id in marked:
            with self._connection() as connection:
                owner, cancelled, ends_at = connection.execute(
                    select(VisitRow.owner_subject, VisitRow.cancelled, VisitRow.ends_at)
                    .where(VisitRow.id == visit_id)
                    .with_for_update()
                ).one()
                move_events(
                    connection, self._queue, [visit_id], owner, now,
                    cancelled=cancelled, ended=ends_at <= now,
                )  # fmt: skip
                connection.execute(
                    delete(VisitCalendarTransferRow).where(
                        VisitCalendarTransferRow.visit_id == visit_id
                    )
                )
                connection.commit()
        return len(marked)

    def queue_unmirrored_visits(self, now: datetime) -> int:
        """The one-off queueing of the visits planned before this release (Q-3 A, Q-A9 A): a
        create, record and job in one transaction, for each visit not cancelled, not ended at
        `now` and with no event record. Idempotent: a visit with a record is never queued again.
        The count queued."""
        candidates = (
            select(VisitRow.id, VisitRow.owner_subject)
            .where(
                VisitRow.cancelled.is_(False),
                VisitRow.ends_at > now,
                not_(exists().where(CalendarEventRow.visit_id == VisitRow.id)),
            )
            .order_by(VisitRow.id)
        )
        with self._connection() as connection:
            found = connection.execute(candidates).all()
            for visit_id, owner in found:
                record_create(connection, visit_id, owner, self._queue.new_event_id(visit_id), now)
            connection.commit()
        return len(found)

    def read_owner_events(self, owner_subject: str) -> list[TrackedEvent]:
        """Every confirmed event record of the owner, with its visit's times, cancelled, Moved and
        Awaiting-decision state, and whether the visit is still that owner's and the event not
        due for removal: what a poll compares (the EKO-5-03 addendum draft, section 9). No customer
        value. Reads only; in record order."""
        statement = (
            select(
                CalendarEventRow.id,
                CalendarEventRow.visit_id,
                CalendarEventRow.event_id,
                CalendarEventRow.synced_starts_at,
                CalendarEventRow.synced_ends_at,
                CalendarEventRow.written_updated_at,
                CalendarEventRow.sending_starts_at,
                CalendarEventRow.sending_ends_at,
                VisitRow.starts_at,
                VisitRow.ends_at,
                VisitRow.cancelled,
                VisitRow.moved,
                VisitRow.awaiting_decision,
                and_(
                    VisitRow.owner_subject == CalendarEventRow.owner_subject,
                    not_(_retired(CalendarEventRow.id)),
                ),
            )
            .join(VisitRow, VisitRow.id == CalendarEventRow.visit_id)
            .where(
                CalendarEventRow.owner_subject == owner_subject,
                CalendarEventRow.state == EventState.CONFIRMED.value,
            )
            .order_by(CalendarEventRow.id)
        )
        with self._connection() as connection:
            rows = connection.execute(statement).all()
            connection.commit()
        return [TrackedEvent(*row) for row in rows]

    def comparable_records(self, owner_subject: str) -> list[ComparedRecord]:
        """Every event record of the owner whose create the provider confirmed and that still holds
        an event in the calendar ("confirmed", "removal not carried out"), whatever its visit's
        state: what a relink comparison looks for (the EKO-5-05 addendum draft, section 2). The
        event record table only; a pending or deleted record is never one. In record order."""
        statement = (
            select(CalendarEventRow.id, CalendarEventRow.visit_id, CalendarEventRow.event_id)
            .where(
                CalendarEventRow.owner_subject == owner_subject,
                CalendarEventRow.state.in_(_CONFIRMED),
                CalendarEventRow.confirmed_at.is_not(None),
            )
            .order_by(CalendarEventRow.id)
        )
        with self._connection() as connection:
            rows = connection.execute(statement).all()
            connection.commit()
        return [ComparedRecord(*row) for row in rows]

    def apply_provider_times(
        self,
        visit_id: uuid.UUID,
        record_id: uuid.UUID,
        starts_at: datetime,
        ends_at: datetime,
        provider_updated_at: datetime,
        now: datetime,
        seen: SyncSeen,
    ) -> Applied:
        """A time change made in the provider at `provider_updated_at`, written to the visit: its
        start and end, and Moved when the start differs; the record's last synchronised times in
        the same transaction (R-11). Under the visit's row lock, and only while the visit is
        Planned at `now`, the record is confirmed and still holds `seen`, and no update of the
        record was committed at or after the provider's instant (ADR-0006 *Conflict rule*: the
        later change wins, the application a tie). The visit must still be the record's owner's
        and the event not due for removal, judged under that lock, not when the poll or job read
        it."""
        with self._connection() as connection:
            # The owner judged under this lock, not when the poll or job read it: a reassignment
            # writes it on this row (S-01). Whether the event is due for removal is judged below,
            # by a statement started after the wait.
            planned = connection.execute(
                select(VisitRow.id)
                .where(
                    VisitRow.id == visit_id,
                    VisitRow.cancelled.is_(False),
                    VisitRow.awaiting_decision.is_(False),
                    VisitRow.ends_at > now,
                    VisitRow.owner_subject
                    == select(CalendarEventRow.owner_subject)
                    .where(CalendarEventRow.id == record_id)
                    .scalar_subquery(),
                )
                .with_for_update()
            ).scalar_one_or_none()
            held = connection.execute(
                select(
                    CalendarEventRow.synced_starts_at,
                    CalendarEventRow.synced_ends_at,
                    CalendarEventRow.written_updated_at,
                    CalendarEventRow.sending_starts_at,
                    CalendarEventRow.sending_ends_at,
                )
                .where(
                    CalendarEventRow.id == record_id,
                    CalendarEventRow.visit_id == visit_id,
                    CalendarEventRow.state == EventState.CONFIRMED.value,
                    not_(_retired(CalendarEventRow.id)),
                )
                .with_for_update()
            ).one_or_none()
            if planned is None or held is None or SyncSeen(*held) != seen:
                connection.rollback()
                return Applied.NOT_APPLIED
            later = connection.execute(
                select(
                    exists().where(
                        BackgroundJobRow.record_id == record_id,
                        BackgroundJobRow.kind == JobKind.UPDATE.value,
                        BackgroundJobRow.created_at >= provider_updated_at,
                    )
                )
            ).scalar_one()
            if later:
                connection.rollback()
                return Applied.APPLICATION_WINS
            connection.execute(
                update(VisitRow)
                .where(VisitRow.id == visit_id)
                .values(
                    starts_at=starts_at,
                    ends_at=ends_at,
                    moved=or_(VisitRow.moved, VisitRow.starts_at != starts_at),
                )
            )
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == record_id)
                .values(synced_starts_at=starts_at, synced_ends_at=ends_at)
            )
            connection.commit()
        return Applied.APPLIED

    def record_awaiting_decision(
        self, visit_id: uuid.UUID, record_id: uuid.UUID, now: datetime
    ) -> bool:
        """A deletion in the provider, confirmed by a read answered "deleted or absent": the visit
        Awaiting decision and its record "deleted", so it is neither compared nor read again, in
        one transaction under the visit's row lock, and only while the visit is Planned at `now`
        and the record pending or confirmed, and while the visit is still the record's owner's and
        the event not due for removal (the EKO-5-03 addendum draft, sections 1, 2 and 8). Whether
        it was recorded."""
        with self._connection() as connection:
            # The owner judged under this lock, not when the poll or job read it: a reassignment
            # writes it on this row (S-01). Whether the event is due for removal is judged below,
            # by a statement started after the wait.
            planned = connection.execute(
                select(VisitRow.id)
                .where(
                    VisitRow.id == visit_id,
                    VisitRow.cancelled.is_(False),
                    VisitRow.awaiting_decision.is_(False),
                    VisitRow.ends_at > now,
                    VisitRow.owner_subject
                    == select(CalendarEventRow.owner_subject)
                    .where(CalendarEventRow.id == record_id)
                    .scalar_subquery(),
                )
                .with_for_update()
            ).scalar_one_or_none()
            live = connection.execute(
                select(CalendarEventRow.id)
                .where(
                    CalendarEventRow.id == record_id,
                    CalendarEventRow.visit_id == visit_id,
                    CalendarEventRow.state.in_(_LIVE),
                    not_(_retired(CalendarEventRow.id)),
                )
                .with_for_update()
            ).scalar_one_or_none()
            if planned is None or live is None:
                connection.rollback()
                return False
            connection.execute(
                update(VisitRow).where(VisitRow.id == visit_id).values(awaiting_decision=True)
            )
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == record_id)
                .values(state=EventState.DELETED.value)
            )
            connection.commit()
        return True

    # Jobs and records ------------------------------------------------------------------------

    def queue_update(self, record_id: uuid.UUID, now: datetime) -> bool:
        """One update of a confirmed record, unless a job of the record is left already: the
        write-back of a time the visit cannot hold, or the rewrite of an event written before the
        environment key (EKO-5-03). Whether it was queued."""
        with self._connection() as connection:
            confirmed = connection.execute(
                select(CalendarEventRow.id)
                .where(
                    CalendarEventRow.id == record_id,
                    CalendarEventRow.state == EventState.CONFIRMED.value,
                )
                .with_for_update()
            ).scalar_one_or_none()
            left = connection.execute(
                select(exists().where(BackgroundJobRow.record_id == record_id))
            ).scalar_one()
            if confirmed is None or left:
                connection.commit()
                return False
            _append(connection, [record_id], JobKind.UPDATE, now, now)
            connection.commit()
        return True

    def flag_waiting(self, now: datetime) -> None:
        """Flags every visit with a job whose record's owner has no working link, or a job not
        confirmed within 1 minute of its commit (ADR-0006 *Retry*, Q-A3 A)."""
        waiting = (
            select(CalendarEventRow.visit_id)
            .join(BackgroundJobRow, BackgroundJobRow.record_id == CalendarEventRow.id)
            .where(
                BackgroundJobRow.kind.in_(VISIT_JOBS),
                or_(
                    not_(_working_link(CalendarEventRow.owner_subject)),
                    BackgroundJobRow.created_at <= now - NOT_CONFIRMED_AFTER,
                ),
            )
            .distinct()
        )
        with self._connection() as connection:
            visits = connection.execute(waiting).scalars().all()
            _set_flag(connection, visits, True, only_change=True)
            connection.commit()

    def claim(self, now: datetime, busy: Sequence[uuid.UUID] = ()) -> ClaimedJob | None:
        """A due visit job whose record's owner has a working link and whose record has no earlier
        job left, taken with `SKIP LOCKED` and leased; `busy` jobs are never taken. A job due for
        `AGED_AFTER` or more comes first, the earliest due first, so neither a retry nor the
        oldest of a burst waits past bound B (ADR-0006-C40). Among the others, first attempts
        come first, the newest commit first, so a backlog never holds a new change past its
        bound (ADR-0006-C33, R-02); then retries, the earliest due first. The order only sorts
        the claimable jobs: a visit's later job still never overtakes an earlier one. None, with
        nothing leased, when the owner's link stopped working between the two statements
        (R-05)."""
        aged = BackgroundJobRow.due_at <= now - AGED_AFTER
        earlier = aliased(BackgroundJobRow)
        due = (
            select(BackgroundJobRow.id)
            .join(CalendarEventRow, CalendarEventRow.id == BackgroundJobRow.record_id)
            .where(
                BackgroundJobRow.kind.in_(VISIT_JOBS),
                BackgroundJobRow.due_at <= now,
                _working_link(CalendarEventRow.owner_subject),
                not_(
                    exists().where(
                        earlier.record_id == BackgroundJobRow.record_id,
                        earlier.position < BackgroundJobRow.position,
                    )
                ),
            )
            .order_by(
                case((aged, 0), else_=1),
                case((aged, BackgroundJobRow.due_at), else_=None).nulls_last(),
                case((_FIRST_ATTEMPT, 0), else_=1),
                case((_FIRST_ATTEMPT, BackgroundJobRow.created_at), else_=None).desc().nulls_last(),
                BackgroundJobRow.due_at,
                BackgroundJobRow.position,
                BackgroundJobRow.id,
            )  # fmt: skip
            .limit(1)
            .with_for_update(of=BackgroundJobRow, skip_locked=True)
        )
        if busy:
            due = due.where(BackgroundJobRow.id.not_in(busy))
        with self._connection() as connection:
            job = connection.execute(
                update(BackgroundJobRow)
                .where(BackgroundJobRow.id == due.scalar_subquery())
                .values(due_at=now + VISIT_LEASE)
                .returning(
                    BackgroundJobRow.id,
                    BackgroundJobRow.kind,
                    BackgroundJobRow.record_id,
                    BackgroundJobRow.attempts,
                )
            ).one_or_none()
            if job is None:
                connection.commit()
                return None
            found = connection.execute(
                select(
                    CalendarEventRow.visit_id, CalendarLinkRow.owner_subject, CalendarLinkRow.token
                )
                .join(
                    CalendarLinkRow, CalendarLinkRow.owner_subject == CalendarEventRow.owner_subject
                )
                .where(
                    CalendarEventRow.id == job[2],
                    CalendarLinkRow.state == LinkState.LINKED.value,
                    CalendarLinkRow.token.is_not(None),
                )
            ).one_or_none()
            if found is None:
                # The link was lost since the first statement: the lease is not kept.
                connection.rollback()
                return None
            connection.commit()
        return ClaimedJob(job[0], JobKind(job[1]), job[2], found[0], job[3], found[1],
                          bytes(found[2]))  # fmt: skip

    def next_due(self) -> datetime | None:
        """The earliest due instant of a visit job whose owner has a working link."""
        with self._connection() as connection:
            due: datetime | None = connection.execute(
                select(func.min(BackgroundJobRow.due_at))
                .join(CalendarEventRow, CalendarEventRow.id == BackgroundJobRow.record_id)
                .where(
                    BackgroundJobRow.kind.in_(VISIT_JOBS),
                    _working_link(CalendarEventRow.owner_subject),
                )
            ).scalar_one()
            connection.commit()
        return due

    def create_sent(self, record_id: uuid.UUID, visit_id: uuid.UUID, now: datetime) -> bool:
        """Before a create is handed to the provider: from now on it may be sent and unanswered.
        False, with nothing written, when the visit's customer is archived or not the visit
        owner's (#393). The customer row is locked `FOR SHARE`, before the event record, so an
        archive or a reassignment in flight is waited for and the customer judged as committed.
        The visit row is not locked and may be read as it was before the wait, which can only
        refuse a visit that is moving owner, whose job ends anyway. The lock ends with this
        transaction, before the provider is called."""
        with self._connection() as connection:
            allowed = connection.execute(
                select(
                    and_(
                        CustomerRow.archived_at.is_(None),
                        CustomerRow.owner_subject == VisitRow.owner_subject,
                    )
                )
                .join(VisitRow, VisitRow.customer_id == CustomerRow.id)
                .where(VisitRow.id == visit_id)
                .with_for_update(read=True, of=CustomerRow)
            ).scalar_one_or_none()
            if not allowed:
                return False
            # Judged again by a statement of its own, after the wait: a record retired meanwhile is
            # never sent, also when the customer is back with its owner (A to B to A).
            marked = connection.execute(
                update(CalendarEventRow)
                .where(
                    CalendarEventRow.id == record_id,
                    CalendarEventRow.state == EventState.PENDING.value,
                    not_(_retired(CalendarEventRow.id)),
                )
                .values(create_sent_at=now)
                .returning(CalendarEventRow.id)
            ).scalar_one_or_none()
            if marked is None:
                connection.rollback()
                return False
            connection.commit()
        return True

    def update_sent(self, record_id: uuid.UUID, starts_at: datetime, ends_at: datetime) -> None:
        """Before an update is handed to the provider: the times it sends (R-01)."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == record_id)
                .values(sending_starts_at=starts_at, sending_ends_at=ends_at)
            )
            connection.commit()

    def adopt_in_flight(self, record_id: uuid.UUID, updated_at: datetime) -> None:
        """A read-back holding the in-flight update's times under an `updated` the application
        never recorded: that update reached the calendar and its answer was lost, or not
        recorded. It becomes the last synchronised write (R-01)."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarEventRow)
                .where(
                    CalendarEventRow.id == record_id,
                    CalendarEventRow.sending_starts_at.is_not(None),
                )
                .values(
                    synced_starts_at=CalendarEventRow.sending_starts_at,
                    synced_ends_at=CalendarEventRow.sending_ends_at,
                    written_updated_at=updated_at,
                    sending_starts_at=None,
                    sending_ends_at=None,
                )
            )
            connection.commit()

    def written(
        self,
        job: ClaimedJob,
        starts_at: datetime,
        ends_at: datetime,
        updated_at: datetime,
        now: datetime,
    ) -> None:
        """The provider confirmed a create or an update with these times: the record confirmed,
        its synchronised times and the write's `updated` kept, the job done."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == job.record_id)
                .values(
                    state=EventState.CONFIRMED.value,
                    confirmed_at=func.coalesce(CalendarEventRow.confirmed_at, now),
                    synced_starts_at=starts_at,
                    synced_ends_at=ends_at,
                    written_updated_at=updated_at,
                    sending_starts_at=None,
                    sending_ends_at=None,
                )
            )
            _done(connection, job, now)
            connection.commit()

    def taken_as_created(
        self, job: ClaimedJob, starts_at: datetime, ends_at: datetime, updated_at: datetime,
        now: datetime,
    ) -> None:  # fmt: skip
        """An "already exists" answer showing this visit's live, marked event: the record is
        confirmed with the times read, and the job becomes the update that carries the visit's
        current values (ADR-0006 *No second event*)."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == job.record_id)
                .values(
                    state=EventState.CONFIRMED.value,
                    confirmed_at=now,
                    synced_starts_at=starts_at,
                    synced_ends_at=ends_at,
                    written_updated_at=updated_at,
                )
            )
            connection.execute(
                update(BackgroundJobRow)
                .where(BackgroundJobRow.id == job.id)
                .values(kind=JobKind.UPDATE.value, attempts=0, due_at=now)
            )
            connection.commit()

    def deleted(self, job: ClaimedJob, now: datetime) -> None:
        """The event is gone from the calendar: the record "deleted", the job done."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == job.record_id)
                .values(state=EventState.DELETED.value)
            )
            _done(connection, job, now)
            connection.commit()

    def done(self, job: ClaimedJob, now: datetime) -> None:
        """A job with nothing left to do: the visit's latest state already holds."""
        with self._connection() as connection:
            _done(connection, job, now)
            connection.commit()

    def ended(self, job: ClaimedJob, now: datetime) -> None:
        """A job ended unconfirmed: nothing more is sent for it, the visit stays flagged, and its
        later jobs are not held back."""
        with self._connection() as connection:
            # A reassignment that took the job away left the visit to its new owner's jobs.
            if _end_job(connection, job, now):
                _set_flag(connection, [job.visit_id], True)
            connection.commit()

    def retry(self, job: ClaimedJob, attempts: int, due_at: datetime) -> None:
        """A failed attempt: the job waits until `due_at`, the visit is flagged."""
        with self._connection() as connection:
            connection.execute(
                update(BackgroundJobRow)
                .where(BackgroundJobRow.id == job.id)
                .values(attempts=attempts, due_at=due_at)
            )
            _set_flag(connection, [job.visit_id], True)
            connection.commit()

    def removal_not_carried_out(self, job: ClaimedJob, retry_at: datetime, now: datetime) -> None:
        """A deletion the provider refused (Q-A7 A): recorded on the record, this job ended, and a
        new deletion queued for the retry instant; the visit stays flagged."""
        with self._connection() as connection:
            connection.execute(
                select(CalendarEventRow.id)
                .where(CalendarEventRow.id == job.record_id)
                .with_for_update()
            )
            connection.execute(
                update(CalendarEventRow)
                .where(CalendarEventRow.id == job.record_id)
                .values(state=EventState.REMOVAL_NOT_CARRIED_OUT.value)
            )
            _end_job(connection, job, now)
            _append(connection, [job.record_id], JobKind.DELETE, retry_at, now)
            _set_flag(connection, [job.visit_id], True)
            connection.commit()


def _done(connection: Connection, job: ClaimedJob, now: datetime) -> None:
    """The job confirmed; the flag cleared only when nothing of its visit is left to carry out."""
    _end_job(connection, job, now)
    _clear_flag(connection, job.visit_id, job.record_id)


def _clear_flag(
    connection: Connection, visit_id: uuid.UUID, confirmed: uuid.UUID | None = None
) -> None:
    """The visit's flag cleared, unless a job of it is left or a write of an event of it other than
    `confirmed` was refused for good: a create never confirmed, or an update sent and not recorded
    as written (EKO-5-06: the old event's deletion says nothing about the new event). The flag's
    row is locked first and the rest judged by a statement after the wait: a visit's deletion and
    create may end at once, and the later of the two must see that the other is done."""
    connection.execute(
        select(VisitCalendarSyncRow.visit_id)
        .where(VisitCalendarSyncRow.visit_id == visit_id)
        .with_for_update()
    )
    left = connection.execute(
        select(
            or_(
                exists().where(
                    BackgroundJobRow.record_id == CalendarEventRow.id,
                    CalendarEventRow.visit_id == visit_id,
                    BackgroundJobRow.kind.in_(VISIT_JOBS),
                ),
                exists().where(
                    CalendarEventRow.visit_id == visit_id,
                    CalendarEventRow.id.is_distinct_from(confirmed),
                    or_(
                        CalendarEventRow.state == EventState.PENDING.value,
                        and_(
                            CalendarEventRow.state == EventState.CONFIRMED.value,
                            CalendarEventRow.sending_starts_at.is_not(None),
                        ),
                    ),
                ),
            )
        )
    ).scalar_one()
    if not left:
        _set_flag(connection, [visit_id], False)


def _end_job(connection: Connection, job: ClaimedJob, now: datetime) -> bool:
    """The job removed, and its record's next job, held behind it, due no earlier than `now`
    (ADR-0006-C40, G-B A), so it is not taken ahead of newer changes as overdue; its place in the
    queue and whether it is due are unchanged. The record's jobs are locked in identifier order
    first, as `resume_owner_jobs` locks an owner's, so the two never wait on each other in a
    cycle. Whether the job was still there."""
    connection.execute(
        select(BackgroundJobRow.id)
        .where(BackgroundJobRow.record_id == job.record_id)
        .order_by(BackgroundJobRow.id)
        .with_for_update()
    )
    removed = connection.execute(
        delete(BackgroundJobRow).where(BackgroundJobRow.id == job.id).returning(BackgroundJobRow.id)
    ).scalar_one_or_none()
    next_job = connection.execute(
        select(BackgroundJobRow.id, BackgroundJobRow.due_at)
        .where(BackgroundJobRow.record_id == job.record_id, BackgroundJobRow.kind.in_(VISIT_JOBS))
        .order_by(BackgroundJobRow.position)
        .limit(1)
    ).one_or_none()
    if next_job is not None and next_job[1] < now:
        connection.execute(
            update(BackgroundJobRow).where(BackgroundJobRow.id == next_job[0]).values(due_at=now)
        )
    return removed is not None


def _set_flag(
    connection: Connection,
    visit_ids: Sequence[uuid.UUID],
    value: bool,
    *,
    only_change: bool = False,
) -> None:
    """The visits' Unsynchronised flag; a visit with no flag row gets one."""
    if not visit_ids:
        return
    statement = upsert(VisitCalendarSyncRow).values(
        [{"visit_id": visit_id, "unsynchronised": value} for visit_id in sorted(set(visit_ids))]
    )
    statement = statement.on_conflict_do_update(
        index_elements=[VisitCalendarSyncRow.visit_id],
        set_={"unsynchronised": value},
        where=VisitCalendarSyncRow.unsynchronised.is_not(value) if only_change else None,
    )
    connection.execute(statement)


class Resumed(Enum):
    """Which of an owner's visit jobs a link makes due at its instant (ADR-0006-C40, G-B A)."""

    # A first link, or a relink of a link that did not work: every suspended job.
    ALL = "all"
    # A lost link restored by the worker: a job that fell due while it was lost; a later one keeps
    # its scheduled instant (R-01).
    OVERDUE = "overdue"
    # A relink of a working link: nothing was suspended, so only a job due later is due at once,
    # as before EKO-5-08 (R-01).
    LATER = "later"


def resume_owner_jobs(
    connection: Connection, owner: str, now: datetime, which: Resumed = Resumed.ALL
) -> None:
    """At a link of `owner`'s calendar (C-3 A): `which` of their visit jobs are due at once and run
    in order, each due from the link, not from its commit, so a long-suspended backlog is not taken
    ahead of newer changes as overdue (ADR-0006-C40, G-B A). A deletion waiting as a removal not
    carried out keeps its 24-hour instant (D-7 on #329). Never commits."""
    records = select(CalendarEventRow.id).where(
        CalendarEventRow.owner_subject == owner,
        CalendarEventRow.state != EventState.REMOVAL_NOT_CARRIED_OUT.value,
    )
    chosen: list[ColumnElement[bool]] = [
        BackgroundJobRow.kind.in_(VISIT_JOBS),
        BackgroundJobRow.record_id.in_(records),
    ]
    if which is Resumed.OVERDUE:
        chosen.append(BackgroundJobRow.due_at < now)
    elif which is Resumed.LATER:
        chosen.append(BackgroundJobRow.due_at > now)
    # Locked in identifier order, as a job's end locks its record's (`_end_job`).
    suspended = list(
        connection.execute(
            select(BackgroundJobRow.id)
            .where(*chosen)
            .order_by(BackgroundJobRow.id)
            .with_for_update()
        ).scalars()
    )
    if suspended:
        connection.execute(
            update(BackgroundJobRow).where(BackgroundJobRow.id.in_(suspended)).values(due_at=now)
        )


def take_up_removals(connection: Connection, owner: str, now: datetime) -> None:
    """At the outcome "used" of a relink comparison (EKO-5-05, C-3 A on #379): the deletion jobs of
    `owner`'s removals not carried out are due at `now`, not at their 24-hour instant (ADR-0006
    *Removals not carried out*, "taken up again ... at each link or relink"). Never commits."""
    records = select(CalendarEventRow.id).where(
        CalendarEventRow.owner_subject == owner,
        CalendarEventRow.state == EventState.REMOVAL_NOT_CARRIED_OUT.value,
    )
    # Locked in identifier order, as a job's end locks its record's (`_end_job`).
    waiting = list(
        connection.execute(
            select(BackgroundJobRow.id)
            .where(
                BackgroundJobRow.kind == JobKind.DELETE.value,
                BackgroundJobRow.record_id.in_(records),
                BackgroundJobRow.due_at > now,
            )
            .order_by(BackgroundJobRow.id)
            .with_for_update()
        ).scalars()
    )
    if waiting:
        connection.execute(
            update(BackgroundJobRow).where(BackgroundJobRow.id.in_(waiting)).values(due_at=now)
        )


def has_confirmed_event(owner: SQLColumnExpression[str] | str) -> Exists:
    """Whether `owner` has an event record the provider confirmed (C-3 A), as a condition."""
    return exists().where(
        CalendarEventRow.owner_subject == owner,
        CalendarEventRow.state.in_(_CONFIRMED),
        CalendarEventRow.confirmed_at.is_not(None),
    )
