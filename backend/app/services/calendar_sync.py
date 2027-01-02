"""The worker's visit jobs: mirroring app visits into the owner's calendar (EKO-5-02; VIS-1, VIS-3,
VIS-6, VIS-7, PRH-1; ADR-0006 *Background work*, *Event content*, *Read before write*, *Retry of
Unsynchronised visits*; the EKO-5-02 addendum draft, sections 2 to 9; C-1 A, C-2 A, C-3 A).

A pass, at one instant:

- once per process, queues a create for every open visit planned before this release (Q-A9 A);
- once per process, moves the events of visits reassigned before EKO-5-06 (`move_marked_visits`);
- ends, unsent, the jobs of an event record whose owner is not its visit's, unless the event is
  due for removal (Q-A8 A): then its deletion alone is sent (EKO-5-06); and flags every visit whose
  owner has no working link or whose change is not confirmed within 1 minute (Q-A3 A); those
  owners' jobs stay queued, suspended, never discarded;
- ends, unsent, a create whose customer is archived or not the visit owner's, the visit flagged
  (#393);
- runs every due job whose owner's link works and whose event has no earlier job left, one job of an
  event at a time, in queue order: a moved visit's deletion and create may run together. A job reads
  the visit when it runs and sends its current values: a create under the identifier chosen before
  the first attempt; an update read first and written conditional on the version read; a deletion. A
  failure waits on the ADR-0006 cadence, at least as long as the provider asked; an answer that
  cannot succeed ends the job, the visit flagged; a refused deletion is recorded as not carried out
  and retried every 24 hours.

Since EKO-5-03 the interim answers of C-2 A are lifted for a visit Planned when its job runs (the
EKO-5-03 addendum draft, section 7; G-2 A): a time change made in the calendar is taken when it is
later than the application's latest change of the event and is a time the visit can hold (*Read
before write*, *Conflict rule*; a tie goes to the application, and a time the visit cannot hold is
overwritten by the visit's own); a cancelled or absent event, and an update answered gone and then
read gone, put the visit into Awaiting decision; a refused version goes back to the read; an
"already exists" answer for a cancelled event puts the visit into Awaiting decision. Kept: an
"already exists" answer for a live event without this visit's marker ends the job, and a visit not
Planned when its update job runs ends it, nothing written, on a change or deletion in the calendar.

The flag is cleared only when a job is confirmed and no later job of its visit is left. Only this
module calls the provider for a visit, and only from the worker. Log lines carry job outcomes and
counts only: never a customer value, a token, a request body or a provider message.
"""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID

from app.core.clock import Clock
from app.core.crypto import SealBroken, Sealer
from app.data.calendar_events import (
    Applied,
    CalendarEventStore,
    ClaimedJob,
    EventRecord,
    SyncSeen,
    SyncVisit,
)
from app.data.sessions import StorageUnavailable
from app.domain.calendar_events import (
    REMOVAL_RETRY,
    EventState,
    JobKind,
    event_fields,
    holdable,
    marker,
    provider_time_change,
)
from app.domain.calendar_link import retry_wait
from app.domain.customers import Address
from app.integrations.calendar import (
    CalendarProvider,
    EventContent,
    EventExists,
    EventGone,
    EventRejected,
    GrantRefused,
    ProviderEvent,
    ProviderUnavailable,
    VersionRefused,
)
from app.services.calendar_link import open_credential

logger = logging.getLogger(__name__)

# ADR-0006 *Change detection* and the addendum draft, section 5: the queue is read at least every
# 10 seconds; this leaves the refresh and the request inside the 15-second bound.
POLL_SECONDS = 5.0
MIN_WAIT_SECONDS = 0.1
RETRY_SECONDS = 5.0
# Jobs of different visits run side by side, so one held request never delays another's first
# attempt (ADR-0006-C33).
PARALLEL_JOBS = 4
# A pass run on a fixed instant takes at most this many jobs.
JOBS_PER_PASS = 200
# An update whose version is refused reads again at most this often in one attempt; then it waits
# on the retry cadence (EKO-5-03: a refused version goes back to the read).
READS_PER_UPDATE = 3


class VisitJobs:
    def __init__(
        self,
        store: CalendarEventStore,
        provider: CalendarProvider,
        sealer: Sealer,
        environment: str,
    ) -> None:
        self._store = store
        self._provider = provider
        self._sealer = sealer
        self._environment = environment
        self._moved_marked = False
        self._queued_unmirrored = False

    # Passes ------------------------------------------------------------------------------------

    def run_once(self, now: datetime) -> float:
        """One pass at `now`, every job run in turn; the seconds to wait before the next."""
        try:
            self._prepare(now)
            for _ in range(JOBS_PER_PASS):
                job = self._store.claim(now)
                if job is None:
                    break
                self._run(job, now)
            return self._wait(now)
        except StorageUnavailable:
            return RETRY_SECONDS

    def serve(self, stop: threading.Event, clock: Clock, first_after: float = 0.0) -> None:
        """The worker's visit-job loop: the first time after `first_after` seconds, it reads the
        queue at least every `POLL_SECONDS` and again as soon as a job ends, so a free slot is
        filled at once (R-02); the jobs of different visits run side by side. Any failure of a
        pass is logged by its type and the loop goes on (R-05). Returns once `stop` is set and
        its jobs have ended."""
        busy: dict[UUID, Future[None]] = {}
        lock = threading.Lock()
        woken = threading.Event()

        def release(job_id: UUID) -> Callable[[Future[None]], None]:
            def done(future: Future[None]) -> None:
                with lock:
                    busy.pop(job_id, None)
                woken.set()

            return done

        prepared_at: float | None = None
        with ThreadPoolExecutor(max_workers=PARALLEL_JOBS) as pool:
            if stop.wait(first_after):
                return
            while not stop.is_set():
                try:
                    if prepared_at is None or clock.monotonic() - prepared_at >= POLL_SECONDS:
                        self._prepare(clock.now())
                        prepared_at = clock.monotonic()
                    while True:
                        with lock:
                            taken = list(busy)
                        if len(taken) >= PARALLEL_JOBS:
                            break
                        job = self._store.claim(clock.now(), taken)
                        if job is None:
                            break
                        future = pool.submit(self._run_now, job, clock)
                        with lock:
                            busy[job.id] = future
                        future.add_done_callback(release(job.id))
                except StorageUnavailable:
                    logger.info("visit jobs wait for the database; the next poll tries again")
                except Exception:
                    # The process formatter writes the exception's type and place only.
                    logger.error("a visit-job pass failed; the loop goes on", exc_info=True)
                woken.wait(POLL_SECONDS)
                woken.clear()

    def _run_now(self, job: ClaimedJob, clock: Clock) -> None:
        try:
            self._run(job, clock.now())
        except StorageUnavailable:
            # The job's lease brings it back once it expires.
            logger.warning("visit job %s could not record its outcome", job.id)
        except Exception:
            # The process formatter writes the exception's type and place only; the job's lease
            # brings it back once it expires.
            logger.error("visit job %s failed", job.id, exc_info=True)

    def _prepare(self, now: datetime) -> None:
        if not self._moved_marked:
            moved = self._store.move_marked_visits(now)
            self._moved_marked = True
            if moved:
                logger.info("moved the events of %d visits reassigned earlier", moved)
        if not self._queued_unmirrored:
            queued = self._store.queue_unmirrored_visits(now)
            self._queued_unmirrored = True
            if queued:
                logger.info("queued %d visits planned before calendar mirroring", queued)
        stopped = self._store.end_stopped_jobs()
        if stopped:
            logger.info("ended %d visit jobs of another owner's visits unsent", stopped)
        self._store.flag_waiting(now)

    def _wait(self, now: datetime) -> float:
        due = self._store.next_due()
        if due is None:
            return POLL_SECONDS
        seconds = (due - now).total_seconds()
        return max(MIN_WAIT_SECONDS, min(POLL_SECONDS, seconds))

    # One job -----------------------------------------------------------------------------------

    def _run(self, job: ClaimedJob, now: datetime) -> None:
        found = self._store.read_sync_visit(job.record_id)
        if found is None:
            self._store.done(job, now)
            return
        record, visit = found
        if job.kind is not JobKind.DELETE:
            if visit.retired:
                # The record's deletion is queued behind this job: nothing else is sent for it.
                logger.info("visit job %s not sent: its event is due for removal", job.id)
                self._store.done(job, now)
                return
            if record.owner_subject != visit.owner_subject:
                logger.info("visit job %s ended unsent: the visit has another owner", job.id)
                self._store.ended(job, now)
                return
        try:
            credential = open_credential(self._sealer, job.owner_subject, job.credential)
        except SealBroken:
            logger.warning("visit job %s: the link's token does not open; retried", job.id)
            self._retry(job, now, None)
            return
        try:
            if job.kind is JobKind.CREATE:
                self._create_job(job, record, visit, credential, now)
            elif job.kind is JobKind.UPDATE:
                self._update_job(job, record, visit, credential, now)
            else:
                self._delete_job(job, record, credential, now)
        except ProviderUnavailable as unavailable:
            self._retry(job, now, unavailable.retry_after)
        except GrantRefused:
            logger.info("visit job %s: the grant was refused; retried", job.id)
            self._retry(job, now, None)
        except (EventRejected, EventExists, VersionRefused, EventGone) as refused:
            # An answer a retry cannot change, met where the job expects none (R-03; ADR-0006
            # *Answers that end a job*): a deletion is recorded as not carried out, any other job
            # ends with the visit flagged.
            outcome = type(refused).__name__
            if job.kind is JobKind.DELETE:
                self._store.removal_not_carried_out(job, now + REMOVAL_RETRY, now)
                logger.info("visit job %s: %s; the deletion is recorded, retried in 24 hours",
                            job.id, outcome)  # fmt: skip
            else:
                logger.info("visit job %s: %s; ended", job.id, outcome)
                self._store.ended(job, now)

    def _retry(self, job: ClaimedJob, now: datetime, asked: float | None) -> None:
        attempts = job.attempts + 1
        wait = retry_wait(attempts, None if asked is None else timedelta(seconds=asked))
        self._store.retry(job, attempts, now + wait)
        logger.info("visit job %s not confirmed at attempt %d", job.id, attempts)

    def _create_job(
        self, job: ClaimedJob, record: EventRecord, visit: SyncVisit, credential: str, now: datetime
    ) -> None:
        if record.state is not EventState.PENDING:
            self._store.done(job, now)
            return
        if visit.cancelled:
            # Nothing to create any more; the visit's deletion job follows this one.
            self._store.done(job, now)
            return
        self._create(job, record, visit, credential, now)

    def _create(
        self, job: ClaimedJob, record: EventRecord, visit: SyncVisit, credential: str, now: datetime
    ) -> None:
        content = self._content_for(record, visit)
        if not self._store.create_sent(record.id, job.visit_id, now):
            logger.info(
                "visit job %s ended unsent: the customer is archived or another owner's", job.id
            )
            self._store.ended(job, now)
            return
        try:
            version = self._provider.create_event(credential, record.event_id, content)
        except EventExists:
            self._already_exists(job, record, visit, credential, now)
            return
        except EventRejected:
            logger.info("visit job %s: the create was rejected; ended", job.id)
            self._store.ended(job, now)
            return
        self._store.written(job, content.starts_at, content.ends_at, version.updated_at, now)
        logger.info("visit job %s: event created", job.id)

    def _already_exists(
        self, job: ClaimedJob, record: EventRecord, visit: SyncVisit, credential: str,
        now: datetime,
    ) -> None:  # fmt: skip
        """ADR-0006 *No second event*: a cancelled event under the identifier is a deletion in the
        calendar (EKO-5-03); a live one without this visit's marker is not taken (Q-6 A)."""
        found = self._provider.read_event(credential, record.event_id)
        if found is None:
            raise ProviderUnavailable
        if found.cancelled:
            self._gone(job, record, visit, now)
            return
        if found.marker != self._record_marker(record):
            logger.info("visit job %s: the identifier is held by an event not taken; ended", job.id)
            self._store.ended(job, now)
            return
        self._store.taken_as_created(job, found.starts_at, found.ends_at, found.updated_at, now)
        logger.info("visit job %s: an earlier create was found; its event is updated", job.id)

    def _update_job(
        self, job: ClaimedJob, record: EventRecord, visit: SyncVisit, credential: str, now: datetime
    ) -> None:
        if visit.cancelled or record.state in (
            EventState.DELETED,
            EventState.REMOVAL_NOT_CARRIED_OUT,
        ):
            self._store.done(job, now)
            return
        if record.state is EventState.PENDING:
            # The create was never confirmed: this is a retry of the same create.
            self._create(job, record, visit, credential, now)
            return
        for _ in range(READS_PER_UPDATE):
            found = self._provider.read_event(credential, record.event_id)
            record = self._adopted(job, record, found)
            if found is None or found.cancelled:
                self._gone(job, record, visit, now)
                return
            if found.marker != self._record_marker(record):
                logger.info("visit job %s: the identifier holds an event not taken; ended", job.id)
                self._store.ended(job, now)
                return
            if self._changed_in_calendar(record, found) and self._calendar_wins(
                job, record, visit, found, now
            ):
                return
            content = self._content_for(record, visit)
            self._store.update_sent(record.id, content.starts_at, content.ends_at)
            # The record as stored now, so a read after a refused version compares against it.
            record = replace(
                record, sending_starts_at=content.starts_at, sending_ends_at=content.ends_at
            )
            try:
                version = self._provider.update_event(
                    credential, record.event_id, content, found.version
                )
            except VersionRefused:
                logger.info("visit job %s: the version was refused; read again", job.id)
                continue
            except EventGone:
                again = self._provider.read_event(credential, record.event_id)
                if again is None or again.cancelled:
                    self._gone(job, record, visit, now)
                    return
                continue
            except EventRejected:
                logger.info("visit job %s: the update was not taken (EventRejected); ended", job.id)
                self._store.ended(job, now)
                return
            self._store.written(job, content.starts_at, content.ends_at, version.updated_at, now)
            logger.info("visit job %s: event updated", job.id)
            return
        raise ProviderUnavailable

    def _changed_in_calendar(self, record: EventRecord, found: ProviderEvent) -> bool:
        return provider_time_change(
            found.starts_at, found.ends_at, found.updated_at,
            record.synced_starts_at, record.synced_ends_at, record.written_updated_at,
            record.sending_starts_at, record.sending_ends_at,
        )  # fmt: skip

    def _calendar_wins(
        self, job: ClaimedJob, record: EventRecord, visit: SyncVisit, found: ProviderEvent,
        now: datetime,
    ) -> bool:  # fmt: skip
        """A time change made in the calendar, met by an update job: whether it ended the job.
        For a visit not Planned now, the job ends unsent (the addendum draft, section 7). A time
        the visit cannot hold is overwritten by the visit's own. Otherwise the later change wins,
        a tie the application's (*Read before write*)."""
        if not _planned(visit, now):
            logger.info("visit job %s: the event changed in the calendar after the visit's end; "
                        "ended", job.id)  # fmt: skip
            self._store.ended(job, now)
            return True
        if not holdable(found.starts_at, found.ends_at, found.all_day):
            return False
        seen = SyncSeen(
            record.synced_starts_at, record.synced_ends_at, record.written_updated_at,
            record.sending_starts_at, record.sending_ends_at,
        )  # fmt: skip
        outcome = self._store.apply_provider_times(
            record.visit_id, record.id, found.starts_at, found.ends_at, found.updated_at, now, seen
        )
        if outcome is Applied.APPLICATION_WINS:
            return False
        if outcome is Applied.APPLIED:
            logger.info("visit job %s: a later change made in the calendar is taken", job.id)
            self._store.done(job, now)
            return True
        # The visit or its record changed meanwhile: the job reads both again at its retry.
        raise ProviderUnavailable

    def _gone(self, job: ClaimedJob, record: EventRecord, visit: SyncVisit, now: datetime) -> None:
        """A read answered "deleted or absent" under the working link: a Planned visit goes into
        Awaiting decision (the addendum draft, sections 1 and 7); any other ends the job unsent."""
        if _planned(visit, now) and self._store.record_awaiting_decision(
            record.visit_id, record.id, now
        ):
            logger.info("visit job %s: the event is deleted in the calendar; awaiting decision",
                        job.id)  # fmt: skip
            self._store.done(job, now)
            return
        logger.info("visit job %s: the event is gone in the calendar; ended", job.id)
        self._store.ended(job, now)

    def _adopted(
        self, job: ClaimedJob, record: EventRecord, found: ProviderEvent | None
    ) -> EventRecord:
        """The record, its in-flight update taken as the last synchronised write when the read
        shows that update's times under an `updated` the application never recorded: the
        provider applied it and the answer was lost, or its outcome not recorded (R-01). Times
        equal to neither stay a change made in the calendar for `_stops`."""
        if (
            found is None
            or found.cancelled
            or found.marker != self._record_marker(record)
            or record.sending_starts_at is None
            or found.updated_at == record.written_updated_at
            or (found.starts_at, found.ends_at)
            != (record.sending_starts_at, record.sending_ends_at)
        ):
            return record
        self._store.adopt_in_flight(record.id, found.updated_at)
        logger.info("visit job %s: an earlier update reached the calendar unanswered", job.id)
        return replace(
            record,
            synced_starts_at=record.sending_starts_at,
            synced_ends_at=record.sending_ends_at,
            written_updated_at=found.updated_at,
            sending_starts_at=None,
            sending_ends_at=None,
        )

    def _delete_job(
        self, job: ClaimedJob, record: EventRecord, credential: str, now: datetime
    ) -> None:
        if record.state is EventState.DELETED:
            self._store.done(job, now)
            return
        if record.state is EventState.PENDING and record.create_sent_at is None:
            # Never sent: there is nothing to delete.
            self._store.deleted(job, now)
            return
        # A create sent and never answered may still land: an absent answer is read again at
        # the next retry step (the addendum draft, section 3; ADR-0006 *Answers that end a job*).
        unanswered = record.state is EventState.PENDING
        if unanswered and job.attempts > 0:
            found = self._provider.read_event(credential, record.event_id)
            if found is None or found.cancelled:
                self._store.deleted(job, now)
                logger.info("visit job %s: the event is absent; deletion done", job.id)
                return
        try:
            self._provider.delete_event(credential, record.event_id)
        except EventGone:
            if unanswered and job.attempts == 0:
                self._retry(job, now, None)
                return
            self._store.deleted(job, now)
            logger.info("visit job %s: the event was already gone; deletion done", job.id)
            return
        except EventRejected:
            self._store.removal_not_carried_out(job, now + REMOVAL_RETRY, now)
            logger.info(
                "visit job %s: the deletion was refused; recorded, retried in 24 hours", job.id
            )
            return
        self._store.deleted(job, now)
        logger.info("visit job %s: event deleted", job.id)

    def _record_marker(self, record: EventRecord) -> str:
        return marker(self._environment, record.visit_id)

    def _content_for(self, record: EventRecord, visit: SyncVisit) -> EventContent:
        fields = event_fields(
            visit.name,
            visit.own_address,
            Address(street=visit.street, postal_code=visit.postal_code, town=visit.town),
            visit.country,
            visit.primary_phone,
            visit.starts_at,
            visit.ends_at,
        )
        return EventContent(
            title=fields.title,
            description=fields.description,
            location=fields.location,
            starts_at=fields.starts_at,
            ends_at=fields.ends_at,
            marker=self._record_marker(record),
        )


def _planned(visit: SyncVisit, now: datetime) -> bool:
    """Planned when the job runs: not cancelled and not ended (K-07). A visit Awaiting decision has
    a "deleted" record, so none of its jobs reaches here."""
    return not visit.cancelled and visit.ends_at > now
