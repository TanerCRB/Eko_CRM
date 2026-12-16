"""Calendar links, link transactions and the revocation jobs in PostgreSQL (EKO-5-01; ADR-0006
*Token storage*, *Binding to the rep's own session*, *Background work*; the EKO-5-01 addenda,
sections 3, 4 and 6).

Neither link table is an owned table (Q-A6 A). Every function serving a request takes the caller's
subject as a required parameter and applies it in its statement, so a request value never selects
another staff member's row. The worker's functions serve no request and read across links. This
module sees credentials and verifiers only sealed; it never logs a row value. Every write is its
own short transaction; no transaction stays open while a provider is called.

Since EKO-5-03 the page-open read is a `read_calendar` job naming the link by record identifier
(the EKO-5-03 addendum draft, section 6): the request queues it for the caller's own working link,
at most once per owner in any 30 seconds, and the worker carries it out with the link's poll; the
row is kept until the 30 seconds pass, as the instant of the owner's last request. The link row
itself gains nothing.

Since EKO-5-05 a link held unused is compared by the worker (the EKO-5-05 addendum draft, sections
1 and 3; C-6 A on #379): the completion that holds it writes one `compare_link` job naming it, in
the same transaction, and replaces an earlier one; an unlink deletes it. The worker claims the job
only while its link is held unused with a token, and writes the comparison's outcome conditional
on the link still holding the token the comparison used and that state, so a relink or an unlink in
between wins. The job holds no token, provider message or customer value; the link row no retry
state.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from sqlalchemy import (
    ColumnElement,
    Connection,
    Delete,
    and_,
    delete,
    exists,
    func,
    insert,
    literal,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import InstrumentedAttribute

from app.data.calendar_events import (
    Resumed,
    has_confirmed_event,
    resume_owner_jobs,
    take_up_removals,
)
from app.data.database import Database
from app.data.models import BackgroundJobRow, CalendarLinkRow, CalendarLinkTransactionRow
from app.data.sessions import StorageUnavailable
from app.domain.calendar_link import LinkState

logger = logging.getLogger(__name__)

REVOKE_LINK = "revoke_link"
# EKO-5-03: a page-open read of the link's calendar, carried out by the worker's poll.
READ_CALENDAR = "read_calendar"
# EKO-5-05: the relink comparison of a link held unused, carried out by the worker.
COMPARE_LINK = "compare_link"
# How long a claimed job stays out of other claims if its worker dies before it reports back.
CLAIM_LEASE = timedelta(seconds=60)
# A comparison lists up to 200 pages and reads records directly: a longer lease (EKO-5-05).
COMPARISON_LEASE = timedelta(minutes=5)


@dataclass(frozen=True)
class StoredTransaction:
    session_hash: str
    verifier: bytes
    created_at: datetime


@dataclass(frozen=True)
class StoredLink:
    id: uuid.UUID
    state: LinkState
    has_credential: bool
    # The instant the link was last used successfully: the last completed poll (EKO-5-03).
    last_used_at: datetime | None = None


class UnlinkStart(Enum):
    NO_LINK = "no_link"
    NOTHING_HELD = "nothing_held"
    ALREADY_UNLINKED = "already_unlinked"
    BEGUN = "begun"


@dataclass(frozen=True)
class Unlinking:
    outcome: UnlinkStart
    link_id: uuid.UUID | None = None
    credential: bytes | None = None


@dataclass(frozen=True)
class WorkingLink:
    id: uuid.UUID
    owner_subject: str
    credential: bytes
    # The last successful check, or the link instant before the first.
    checked_at: datetime


@dataclass(frozen=True)
class ReadRequest:
    """A page-open read asked for: whether this request started it, and the instant of the
    request standing for the owner, this one's or the earlier one inside the limit; None when the
    owner has no working link. A poll that carries the request started at or after that instant,
    and its completion is reported at its start, so the page waits for a report at or after it."""

    started: bool
    requested_at: datetime | None


@dataclass(frozen=True)
class ClaimedRevocation:
    job_id: uuid.UUID
    link_id: uuid.UUID
    attempts: int
    owner_subject: str | None
    credential: bytes | None


@dataclass(frozen=True)
class ClaimedComparison:
    """A relink comparison taken by the worker, with the held link it compares (EKO-5-05)."""

    job_id: uuid.UUID
    link_id: uuid.UUID
    attempts: int
    owner_subject: str
    credential: bytes


@dataclass(frozen=True)
class Upcoming:
    """The earliest instants the worker's calendar jobs depend on."""

    job_due_at: datetime | None
    transaction_created_at: datetime | None


class CalendarLinkStore:
    def __init__(self, database: Database) -> None:
        self._engine = database.engine

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        try:
            with self._engine.connect() as connection:
                yield connection
        except SQLAlchemyError as exc:
            # The type only: driver messages carry statement parameters.
            logger.warning("calendar link storage unavailable: %s", type(exc).__name__)
            raise StorageUnavailable from None

    # Link transactions (requests) ---------------------------------------------------------------

    def add_transaction(
        self,
        owner_subject: str,
        session_hash: str,
        state_hash: str,
        verifier: bytes,
        now: datetime,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                insert(CalendarLinkTransactionRow).values(
                    id=uuid.uuid4(),
                    owner_subject=owner_subject,
                    session_hash=session_hash,
                    state_hash=state_hash,
                    verifier=verifier,
                    created_at=now,
                )
            )
            connection.commit()

    def take_transaction(self, owner_subject: str, state_hash: str) -> StoredTransaction | None:
        """Deletes the caller's transaction for this `state` and returns it: a completion consumes
        it whatever its outcome, and a second completion finds nothing."""
        with self._connection() as connection:
            row = connection.execute(
                delete(CalendarLinkTransactionRow)
                .where(
                    CalendarLinkTransactionRow.owner_subject == owner_subject,
                    CalendarLinkTransactionRow.state_hash == state_hash,
                )
                .returning(
                    CalendarLinkTransactionRow.session_hash,
                    CalendarLinkTransactionRow.verifier,
                    CalendarLinkTransactionRow.created_at,
                )
            ).one_or_none()
            connection.commit()
        return None if row is None else StoredTransaction(*row)

    def discard_transactions(self, owner_subject: str, session_hash: str) -> None:
        """The caller's transactions started from this session: a completion naming no live
        `state` of theirs ends them (ADR-0006 *Binding*, step 4)."""
        with self._connection() as connection:
            connection.execute(
                delete(CalendarLinkTransactionRow).where(
                    CalendarLinkTransactionRow.owner_subject == owner_subject,
                    CalendarLinkTransactionRow.session_hash == session_hash,
                )
            )
            connection.commit()

    # Links (requests) ---------------------------------------------------------------------------

    def find(self, owner_subject: str) -> StoredLink | None:
        with self._connection() as connection:
            row = connection.execute(
                select(
                    CalendarLinkRow.id,
                    CalendarLinkRow.state,
                    CalendarLinkRow.token.is_not(None),
                    CalendarLinkRow.last_used_at,
                ).where(CalendarLinkRow.owner_subject == owner_subject)
            ).one_or_none()
            connection.commit()
        if row is None:
            return None
        return StoredLink(row[0], LinkState(row[1]), bool(row[2]), row[3])

    def store(
        self, owner_subject: str, credential: bytes, granted_scope: str, now: datetime
    ) -> LinkState | None:
        """The caller's one link, made or replaced (relink), and the state it was stored in; None,
        writing nothing, while an earlier revocation of theirs is unconfirmed (Q-A3 A).

        EKO-5-02 (C-3 A, Q-A5 A): an owner with an event record the provider confirmed gets the
        link "held unused"; any other owner's link is used at once, and their suspended visit
        jobs are due at once, in the same transaction. Since EKO-5-05 (C-6 A on #379) a held link
        gets its one relink comparison job, due at once, in the same transaction, replacing an
        earlier one; the worker's comparison decides whether it is used. Removals not carried out
        are retried every 24 hours, and at a comparison's outcome "used" (C-3 A on #379), never at
        the completion (D-7 on #329)."""
        with self._connection() as connection:
            held = connection.execute(select(has_confirmed_event(owner_subject))).scalar_one()
            state = LinkState.HELD_UNUSED if held else LinkState.LINKED
            before = connection.execute(
                select(CalendarLinkRow.state, CalendarLinkRow.token.is_not(None))
                .where(CalendarLinkRow.owner_subject == owner_subject)
                .with_for_update()
            ).one_or_none()
            working = before is not None and tuple(before) == (LinkState.LINKED.value, True)
            items = {
                "token": credential,
                "granted_scope": granted_scope,
                "state": state.value,
                "linked_at": now,
                "last_used_at": None,
                "lost_at": None,
            }
            written = connection.execute(
                upsert(CalendarLinkRow)
                .values(id=uuid.uuid4(), owner_subject=owner_subject, **items)
                .on_conflict_do_update(
                    index_elements=[CalendarLinkRow.owner_subject],
                    set_=items,
                    where=CalendarLinkRow.state != LinkState.UNLINKED.value,
                )
                .returning(CalendarLinkRow.id)
            ).one_or_none()
            if written is not None:
                connection.execute(_delete_comparison_job(written[0]))
            if written is not None and state is LinkState.HELD_UNUSED:
                connection.execute(
                    insert(BackgroundJobRow).values(
                        id=uuid.uuid4(),
                        kind=COMPARE_LINK,
                        record_id=written[0],
                        attempts=0,
                        due_at=now,
                        created_at=now,
                    )
                )
            if written is not None and state is LinkState.LINKED:
                which = Resumed.LATER if working else Resumed.ALL
                resume_owner_jobs(connection, owner_subject, now, which)
            connection.commit()
        return None if written is None else state

    def begin_unlink(
        self, owner_subject: str, first_retry_at: datetime, now: datetime
    ) -> Unlinking:
        """Marks the caller's link unlinked and queues its revocation job, in one transaction, so a
        token is never held without the job that ends it. A link holding no token is removed."""
        with self._connection() as connection:
            row = connection.execute(
                select(CalendarLinkRow.id, CalendarLinkRow.state, CalendarLinkRow.token)
                .where(CalendarLinkRow.owner_subject == owner_subject)
                .with_for_update()
            ).one_or_none()
            if row is None:
                connection.commit()
                return Unlinking(UnlinkStart.NO_LINK)
            link_id, state, credential = row
            if state == LinkState.UNLINKED.value:
                connection.commit()
                return Unlinking(UnlinkStart.ALREADY_UNLINKED, link_id)
            if credential is None:
                connection.execute(delete(CalendarLinkRow).where(CalendarLinkRow.id == link_id))
                connection.execute(_delete_comparison_job(link_id))
                connection.commit()
                return Unlinking(UnlinkStart.NOTHING_HELD, link_id)
            connection.execute(
                update(CalendarLinkRow)
                .where(CalendarLinkRow.id == link_id)
                .values(state=LinkState.UNLINKED.value)
            )
            connection.execute(_delete_comparison_job(link_id))
            connection.execute(
                insert(BackgroundJobRow).values(
                    id=uuid.uuid4(),
                    kind=REVOKE_LINK,
                    record_id=link_id,
                    # The unlink's own attempt counts as the first.
                    attempts=1,
                    due_at=first_retry_at,
                    created_at=now,
                )
            )
            connection.commit()
        return Unlinking(UnlinkStart.BEGUN, link_id, bytes(credential))

    def end_unlink(self, owner_subject: str, link_id: uuid.UUID) -> None:
        """The caller's unlinked link and its revocation job, once the access is gone."""
        with self._connection() as connection:
            removed = connection.execute(
                delete(CalendarLinkRow)
                .where(
                    CalendarLinkRow.id == link_id,
                    CalendarLinkRow.owner_subject == owner_subject,
                    CalendarLinkRow.state == LinkState.UNLINKED.value,
                )
                .returning(CalendarLinkRow.id)
            ).one_or_none()
            if removed is not None:
                connection.execute(_delete_revocation_job(link_id))
            connection.commit()

    def postpone_revocation(self, owner_subject: str, link_id: uuid.UUID, due_at: datetime) -> None:
        """The caller's revocation job waits at least as long as the provider asked."""
        with self._connection() as connection:
            linked = select(CalendarLinkRow.id).where(
                CalendarLinkRow.id == link_id, CalendarLinkRow.owner_subject == owner_subject
            )
            connection.execute(
                update(BackgroundJobRow)
                .where(
                    BackgroundJobRow.kind == REVOKE_LINK,
                    BackgroundJobRow.record_id.in_(linked),
                )
                .values(due_at=func.greatest(BackgroundJobRow.due_at, due_at))
            )
            connection.commit()

    # The page-open read (EKO-5-03; the addendum draft, section 6, Q-A3 A) ---------------------

    def request_read(self, owner_subject: str, now: datetime, within: timedelta) -> ReadRequest:
        """A read of the caller's own calendar asked for at `now`: queued for the worker unless
        the caller has no working link or asked within `within` already. One transaction, the
        link row locked first, so concurrent requests of one owner, from any session, are
        decided one after the other."""
        with self._connection() as connection:
            link_id = connection.execute(
                select(CalendarLinkRow.id)
                .where(
                    CalendarLinkRow.owner_subject == owner_subject,
                    CalendarLinkRow.state == LinkState.LINKED.value,
                    CalendarLinkRow.token.is_not(None),
                )
                .with_for_update()
            ).scalar_one_or_none()
            if link_id is None:
                connection.commit()
                return ReadRequest(started=False, requested_at=None)
            recent: datetime | None = connection.execute(
                select(func.max(BackgroundJobRow.created_at)).where(
                    BackgroundJobRow.kind == READ_CALENDAR,
                    BackgroundJobRow.record_id == link_id,
                    BackgroundJobRow.created_at > now - within,
                )
            ).scalar_one()
            if recent is not None:
                connection.commit()
                return ReadRequest(started=False, requested_at=recent)
            connection.execute(_delete_read_jobs(link_id))
            connection.execute(
                insert(BackgroundJobRow).values(
                    id=uuid.uuid4(),
                    kind=READ_CALENDAR,
                    record_id=link_id,
                    attempts=0,
                    due_at=now,
                    created_at=now,
                )
            )
            connection.commit()
        return ReadRequest(started=True, requested_at=now)

    # The worker (no request) -------------------------------------------------------------------

    def requested_reads(self, now: datetime) -> frozenset[uuid.UUID]:
        """The links whose owner asked for a page-open read not carried out yet (EKO-5-03)."""
        with self._connection() as connection:
            found = connection.execute(
                select(BackgroundJobRow.record_id).where(
                    BackgroundJobRow.kind == READ_CALENDAR,
                    BackgroundJobRow.attempts == 0,
                    BackgroundJobRow.due_at <= now,
                )
            ).scalars()
            links = frozenset(found)
            connection.commit()
        return links

    def read_carried_out(self, link_id: uuid.UUID, now: datetime, within: timedelta) -> None:
        """The link's page-open read requested by `now` is carried out: it is kept, no longer due,
        as the instant of the owner's last request; one older than `within` is removed."""
        with self._connection() as connection:
            connection.execute(
                update(BackgroundJobRow)
                .where(
                    BackgroundJobRow.kind == READ_CALENDAR,
                    BackgroundJobRow.record_id == link_id,
                    BackgroundJobRow.attempts == 0,
                    BackgroundJobRow.created_at <= now,
                )
                .values(attempts=1)
            )
            connection.execute(
                delete(BackgroundJobRow).where(
                    BackgroundJobRow.kind == READ_CALENDAR,
                    BackgroundJobRow.attempts > 0,
                    BackgroundJobRow.created_at <= now - within,
                )
            )
            connection.commit()

    def purge_transactions(self, created_at_or_before: datetime) -> int:
        with self._connection() as connection:
            count = connection.execute(
                delete(CalendarLinkTransactionRow).where(
                    CalendarLinkTransactionRow.created_at <= created_at_or_before
                )
            ).rowcount
            connection.commit()
        return int(count or 0)

    def working_links(self) -> list[WorkingLink]:
        """Every link in state "linked" with its sealed credential: the links the check reaches.
        "Unlinked", "access lost" and absent links are never read here."""
        with self._connection() as connection:
            rows = connection.execute(
                select(
                    CalendarLinkRow.id,
                    CalendarLinkRow.owner_subject,
                    CalendarLinkRow.token,
                    func.coalesce(CalendarLinkRow.last_used_at, CalendarLinkRow.linked_at),
                )
                .where(
                    CalendarLinkRow.state == LinkState.LINKED.value,
                    CalendarLinkRow.token.is_not(None),
                )
                .order_by(CalendarLinkRow.id)
            ).all()
            connection.commit()
        return [WorkingLink(r[0], r[1], bytes(r[2]), r[3]) for r in rows]

    def lost_with_credential(self) -> list[WorkingLink]:
        """Links lost because their token did not open with the key in use: the token is kept
        (ADR-0006-C3). Read only to try the key again; never sent anywhere from here."""
        with self._connection() as connection:
            rows = connection.execute(
                select(
                    CalendarLinkRow.id,
                    CalendarLinkRow.owner_subject,
                    CalendarLinkRow.token,
                    CalendarLinkRow.linked_at,
                )
                .where(
                    CalendarLinkRow.state == LinkState.ACCESS_LOST.value,
                    CalendarLinkRow.token.is_not(None),
                )
                .order_by(CalendarLinkRow.id)
            ).all()
            connection.commit()
        return [WorkingLink(r[0], r[1], bytes(r[2]), r[3]) for r in rows]

    def _change_if_unchanged(
        self, link_id: uuid.UUID, expected: LinkState, seen: bytes, **values: object
    ) -> None:
        """Changes the link only if it still holds what the check read: a relink or an unlink
        in between wins."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarLinkRow)
                .where(
                    CalendarLinkRow.id == link_id,
                    CalendarLinkRow.state == expected.value,
                    CalendarLinkRow.token == seen,
                )
                .values(**values)
            )
            connection.commit()

    def mark_checked(self, link_id: uuid.UUID, seen: bytes, now: datetime) -> None:
        self._change_if_unchanged(link_id, LinkState.LINKED, seen, last_used_at=now)

    def mark_lost(self, link_id: uuid.UUID, seen: bytes, now: datetime, *, keep: bool) -> None:
        values: dict[str, object] = {"state": LinkState.ACCESS_LOST.value, "lost_at": now}
        if not keep:
            values["token"] = None
        self._change_if_unchanged(link_id, LinkState.LINKED, seen, **values)

    def mark_restored(self, link_id: uuid.UUID, seen: bytes, now: datetime) -> None:
        """The lost link working again, only if it still holds what the check read; its owner's
        jobs that fell due while it was lost are due at the restore, in the same transaction
        (ADR-0006-C40, G-B A; R-01)."""
        with self._connection() as connection:
            owner = connection.execute(
                update(CalendarLinkRow)
                .where(
                    CalendarLinkRow.id == link_id,
                    CalendarLinkRow.state == LinkState.ACCESS_LOST.value,
                    CalendarLinkRow.token == seen,
                )
                .values(state=LinkState.LINKED.value, lost_at=None)
                .returning(CalendarLinkRow.owner_subject)
            ).scalar_one_or_none()
            if owner is not None:
                resume_owner_jobs(connection, owner, now, Resumed.OVERDUE)
            connection.commit()

    def claim_revocation(self, now: datetime) -> ClaimedRevocation | None:
        """The earliest due revocation job, taken with `SKIP LOCKED` and leased: its due instant
        moves past the lease until its worker reports, so a dead worker's job comes back."""
        with self._connection() as connection:
            due = (
                select(BackgroundJobRow.id)
                .where(BackgroundJobRow.kind == REVOKE_LINK, BackgroundJobRow.due_at <= now)
                .order_by(BackgroundJobRow.due_at, BackgroundJobRow.id)
                .limit(1)
                .with_for_update(skip_locked=True)
                .scalar_subquery()
            )
            job = connection.execute(
                update(BackgroundJobRow)
                .where(BackgroundJobRow.id == due)
                .values(due_at=now + CLAIM_LEASE)
                .returning(
                    BackgroundJobRow.id, BackgroundJobRow.record_id, BackgroundJobRow.attempts
                )
            ).one_or_none()
            if job is None:
                connection.commit()
                return None
            link = connection.execute(
                select(CalendarLinkRow.owner_subject, CalendarLinkRow.token).where(
                    CalendarLinkRow.id == job[1],
                    CalendarLinkRow.state == LinkState.UNLINKED.value,
                )
            ).one_or_none()
            connection.commit()
        if link is None:
            return ClaimedRevocation(job[0], job[1], job[2], None, None)
        sealed = None if link[1] is None else bytes(link[1])
        return ClaimedRevocation(job[0], job[1], job[2], link[0], sealed)

    def retry_revocation(self, job_id: uuid.UUID, attempts: int, due_at: datetime) -> None:
        with self._connection() as connection:
            connection.execute(
                update(BackgroundJobRow)
                .where(BackgroundJobRow.id == job_id)
                .values(attempts=attempts, due_at=due_at)
            )
            connection.commit()

    def finish_revocation(self, job_id: uuid.UUID, link_id: uuid.UUID) -> None:
        """The access is gone, or cannot be withdrawn: the unlinked link and its job."""
        with self._connection() as connection:
            connection.execute(
                delete(CalendarLinkRow).where(
                    CalendarLinkRow.id == link_id,
                    CalendarLinkRow.state == LinkState.UNLINKED.value,
                )
            )
            connection.execute(delete(BackgroundJobRow).where(BackgroundJobRow.id == job_id))
            connection.commit()

    # The relink comparison (EKO-5-05; the addendum draft, sections 1 and 3) -----------------

    def claim_comparison(self, now: datetime) -> ClaimedComparison | None:
        """The earliest due comparison job whose link is held unused with a token, taken with
        `SKIP LOCKED` and leased, so a dead worker's job comes back. A due job whose link is not
        held unused with a token any more is deleted on the way: it has nothing to compare."""
        while True:
            with self._connection() as connection:
                due = (
                    select(BackgroundJobRow.id)
                    .where(BackgroundJobRow.kind == COMPARE_LINK, BackgroundJobRow.due_at <= now)
                    .order_by(BackgroundJobRow.due_at, BackgroundJobRow.id)
                    .limit(1)
                    .with_for_update(skip_locked=True)
                    .scalar_subquery()
                )
                job = connection.execute(
                    update(BackgroundJobRow)
                    .where(BackgroundJobRow.id == due)
                    .values(due_at=now + COMPARISON_LEASE)
                    .returning(
                        BackgroundJobRow.id, BackgroundJobRow.record_id, BackgroundJobRow.attempts
                    )
                ).one_or_none()
                if job is None:
                    connection.commit()
                    return None
                link = connection.execute(
                    select(CalendarLinkRow.owner_subject, CalendarLinkRow.token).where(
                        CalendarLinkRow.id == job[1],
                        CalendarLinkRow.state == LinkState.HELD_UNUSED.value,
                        CalendarLinkRow.token.is_not(None),
                    )
                ).one_or_none()
                if link is None:
                    connection.execute(
                        delete(BackgroundJobRow).where(BackgroundJobRow.id == job[0])
                    )
                    connection.commit()
                    continue
                connection.commit()
            return ClaimedComparison(job[0], job[1], job[2], link[0], bytes(link[1]))

    def queue_unqueued_comparisons(self, now: datetime) -> int:
        """Once at each worker start (C-16 A on #379): a comparison job, due at `now`, for every
        link held unused with a token and no job, held before revision 0018 or after a downgrade
        and upgrade; how many were queued. At most one job per link: the links are locked first,
        skipping any a relink or an unlink is writing (it replaces or deletes the job itself),
        then each insert, a statement of its own and so on a fresh snapshot, re-reads the link and
        its jobs under that lock."""
        with self._connection() as connection:
            candidates = list(
                connection.execute(
                    select(CalendarLinkRow.id)
                    .where(
                        CalendarLinkRow.state == LinkState.HELD_UNUSED.value,
                        CalendarLinkRow.token.is_not(None),
                        ~_has_comparison_job(CalendarLinkRow.id),
                    )
                    .order_by(CalendarLinkRow.id)
                    .with_for_update(of=CalendarLinkRow, skip_locked=True)
                ).scalars()
            )
            queued = 0
            for link_id in candidates:
                queued += connection.execute(
                    insert(BackgroundJobRow).from_select(
                        ["id", "kind", "record_id", "attempts", "due_at", "created_at"],
                        select(
                            literal(uuid.uuid4()),
                            literal(COMPARE_LINK),
                            CalendarLinkRow.id,
                            literal(0),
                            literal(now),
                            literal(now),
                        ).where(
                            CalendarLinkRow.id == link_id,
                            CalendarLinkRow.state == LinkState.HELD_UNUSED.value,
                            CalendarLinkRow.token.is_not(None),
                            ~_has_comparison_job(link_id),
                        ),
                    )
                ).rowcount
            connection.commit()
        return queued

    def retry_comparison(self, job_id: uuid.UUID, attempts: int, due_at: datetime) -> None:
        """A comparison that failed waits until `due_at`; the link stays held unused."""
        with self._connection() as connection:
            connection.execute(
                update(BackgroundJobRow)
                .where(BackgroundJobRow.id == job_id, BackgroundJobRow.kind == COMPARE_LINK)
                .values(attempts=attempts, due_at=due_at)
            )
            connection.commit()

    def still_held(self, link_id: uuid.UUID, seen: bytes) -> bool:
        """Whether the link still holds the token the comparison used, held unused."""
        with self._connection() as connection:
            found = connection.execute(
                select(CalendarLinkRow.id).where(_held_as_seen(link_id, seen))
            ).scalar_one_or_none()
            connection.commit()
        return found is not None

    def comparison_held(self, job_id: uuid.UUID) -> None:
        """The comparison found none of the owner's confirmed records: the link stays held unused
        and gets no further request until its owner relinks or unlinks (until EKO-5-09)."""
        with self._connection() as connection:
            connection.execute(delete(BackgroundJobRow).where(BackgroundJobRow.id == job_id))
            connection.commit()

    def comparison_used(
        self,
        job_id: uuid.UUID,
        link_id: uuid.UUID,
        seen: bytes,
        now: datetime,
        *,
        used_at: datetime | None,
    ) -> bool:
        """The comparison found some of the owner's confirmed records: in one transaction, only
        if the link still holds the token the comparison used and is held unused, the link is
        stored "linked", every one of its owner's visit jobs is due at `now` (the addendum of
        2026-12-10 for a link whose previous row was not "linked" with a token; ADR-0006-C40 "at
        the relink" read as this instant), and their removals not carried out with them (C-3 A
        on #379). `used_at`, the start of a comparison every read of which answered, is the
        link's last successful use, as a poll's start is; None records none. The job is done
        either way. Whether the link was stored "linked"."""
        values: dict[str, object] = {"state": LinkState.LINKED.value}
        if used_at is not None:
            values["last_used_at"] = used_at
        with self._connection() as connection:
            owner = connection.execute(
                update(CalendarLinkRow)
                .where(_held_as_seen(link_id, seen))
                .values(**values)
                .returning(CalendarLinkRow.owner_subject)
            ).scalar_one_or_none()
            if owner is not None:
                resume_owner_jobs(connection, owner, now, Resumed.ALL)
                take_up_removals(connection, owner, now)
            connection.execute(delete(BackgroundJobRow).where(BackgroundJobRow.id == job_id))
            connection.commit()
        return owner is not None

    def comparison_lost(
        self, job_id: uuid.UUID, link_id: uuid.UUID, seen: bytes, now: datetime
    ) -> None:
        """A grant refused at the comparison is lost access: the link "access lost", its token and
        its job deleted, only if it still holds the token the comparison used; nothing else."""
        with self._connection() as connection:
            connection.execute(
                update(CalendarLinkRow)
                .where(_held_as_seen(link_id, seen))
                .values(state=LinkState.ACCESS_LOST.value, lost_at=now, token=None)
            )
            connection.execute(delete(BackgroundJobRow).where(BackgroundJobRow.id == job_id))
            connection.commit()

    def upcoming(self) -> Upcoming:
        with self._connection() as connection:
            # Revocation jobs only: visit jobs (EKO-5-02) have their own reader in the worker.
            job = connection.execute(
                select(func.min(BackgroundJobRow.due_at)).where(
                    BackgroundJobRow.kind == REVOKE_LINK
                )
            ).scalar_one()
            created = connection.execute(
                select(func.min(CalendarLinkTransactionRow.created_at))
            ).scalar_one()
            connection.commit()
        return Upcoming(job, created)


def _delete_read_jobs(link_id: uuid.UUID) -> Delete:
    return delete(BackgroundJobRow).where(
        BackgroundJobRow.kind == READ_CALENDAR, BackgroundJobRow.record_id == link_id
    )


def _delete_comparison_job(link_id: uuid.UUID) -> Delete:
    return delete(BackgroundJobRow).where(
        BackgroundJobRow.kind == COMPARE_LINK, BackgroundJobRow.record_id == link_id
    )


def _has_comparison_job(
    link_id: uuid.UUID | InstrumentedAttribute[uuid.UUID],
) -> ColumnElement[bool]:
    return exists().where(
        BackgroundJobRow.kind == COMPARE_LINK, BackgroundJobRow.record_id == link_id
    )


def _held_as_seen(link_id: uuid.UUID, seen: bytes) -> ColumnElement[bool]:
    """The link still held unused, holding the token a comparison read: a relink or an unlink in
    between wins."""
    return and_(
        CalendarLinkRow.id == link_id,
        CalendarLinkRow.state == LinkState.HELD_UNUSED.value,
        CalendarLinkRow.token == seen,
    )


def _delete_revocation_job(link_id: uuid.UUID) -> Delete:
    return delete(BackgroundJobRow).where(
        BackgroundJobRow.kind == REVOKE_LINK, BackgroundJobRow.record_id == link_id
    )
