"""The worker's relink comparison (EKO-5-05; VIS-8, PRH-3; ADR-0006 *Relinking a different
account*, *Retry* "While access is lost", *Conflict rule*; the EKO-5-05 ADR-0006 addendum draft,
sections 1 to 4; C-3 A, C-5 A to C-8 A on #379).

A link completed by an owner with a confirmed event record is held unused with one `compare_link`
job. The worker takes each due job while its link is still held unused with a token, and:

- refreshes, then lists the owner's calendar as polling does (this environment's key, the
  read-back fields, every page) from a fixed floor before any event the application can have
  written, so past events are listed too;
- looks there for every confirmed record of the owner, past and planned alike: a record is found
  only under its stored identifier, carrying its visit's marker in this environment. A pending or
  deleted record is never looked for; another owner's event is never found, changed or deleted;
- found none while the owner has some: the link stays held unused, the job ends, and nothing
  else is sent for it (the "different account" case, until EKO-5-09);
- found some or all: before the link is used, a poll's work on that same list (a time changed in
  the calendar applied to a Planned visit under *Conflict rule*; each unlisted record of a Planned
  visit read directly, only "deleted or absent" giving Awaiting decision); then, in one transaction
  conditional on the link still holding the token read and still held, the link is stored
  "linked" and the owner's suspended jobs and removals not carried out are due at that instant,
  so no write precedes the list;
- a failed refresh or list decides nothing: the job is retried after 30 seconds, doubling up to 15
  minutes, then every 15 minutes, at least as long as the provider asked, measured from the
  failure. A failed direct read after a list that found some leaves that event to the next poll,
  and the link is used. A grant refused as invalid is lost access: the link "access lost", its
  token and job deleted.

At each worker start, before its first pass, the loop queues a comparison for every link held
unused with a token and no job (C-16 A on #379): links held before revision 0018, or after a
downgrade and upgrade. A link left held by "none found" thus gets one more list per worker start
and nothing else; between starts it gets no further request until its owner relinks or unlinks.

Every instant is read from the clock when it happens (a claim, the comparison's start, the answer,
the failure, the outcome), never once per pass: a list can take minutes (Reviewer R-02).

Log lines carry counts and outcomes only: never a subject, a customer value, an event identifier,
a token or a provider message.
"""

import logging
import threading
from datetime import datetime, timedelta

from app.core.clock import Clock
from app.core.crypto import SealBroken, Sealer
from app.data.calendar_events import CalendarEventStore, ComparedRecord
from app.data.calendar_links import CalendarLinkStore, ClaimedComparison
from app.data.sessions import StorageUnavailable
from app.domain.calendar_events import COMPARISON_FLOOR, marker
from app.domain.calendar_link import retry_wait
from app.integrations.calendar import (
    CalendarProvider,
    GrantRefused,
    ProviderEvent,
    ProviderUnavailable,
)
from app.services.calendar_link import open_credential
from app.services.calendar_poll import CalendarPolls

logger = logging.getLogger(__name__)

# How often the loop looks for a due comparison.
WAKE_SECONDS = 2.0
MIN_WAIT_SECONDS = 0.1
RETRY_SECONDS = 10.0
# Comparisons carried out in one pass at most; the rest wait for the next pass.
COMPARISONS_PER_PASS = 20


class LinkComparisons:
    def __init__(
        self,
        links: CalendarLinkStore,
        events: CalendarEventStore,
        provider: CalendarProvider,
        sealer: Sealer,
        environment: str,
    ) -> None:
        self._links = links
        self._events = events
        self._provider = provider
        self._sealer = sealer
        self._environment = environment
        # The poll's own work on a list, reused once the comparison uses the link (C-7 A).
        self._polls = CalendarPolls(links, events, provider, sealer, environment)

    def run_once(self, clock: Clock) -> float:
        """Every due comparison, in turn; the seconds to wait before the next pass. An idle pass
        costs one statement, so the loop takes little of the worker's small pool."""
        try:
            for _ in range(COMPARISONS_PER_PASS):
                job = self._links.claim_comparison(clock.now())
                if job is None:
                    return WAKE_SECONDS
                self._compare(job, clock)
            return MIN_WAIT_SECONDS
        except StorageUnavailable:
            return RETRY_SECONDS

    def start_up(self, clock: Clock) -> bool:
        """The worker start's queueing of held links without a job; whether it was carried out
        (False while the database is unavailable, so the loop tries again)."""
        try:
            queued = self._links.queue_unqueued_comparisons(clock.now())
        except StorageUnavailable:
            return False
        if queued:
            logger.info("queued %d comparisons of links held without one at worker start", queued)
        return True

    def serve(self, stop: threading.Event, clock: Clock, first_after: float = 0.0) -> None:
        """The worker's comparison loop: once, the start-up queueing; then a pass at least every
        `WAKE_SECONDS`, so a link held at its completion is compared within seconds. Any failure of
        a pass is logged by its type and the loop goes on. Returns once `stop` is set."""
        if stop.wait(first_after):
            return
        started = False
        while not stop.is_set():
            wait = WAKE_SECONDS
            try:
                started = started or self.start_up(clock)
                wait = self.run_once(clock)
            except Exception:
                # The process formatter writes the exception's type and place only.
                logger.error("a relink-comparison pass failed; the loop goes on", exc_info=True)
            stop.wait(wait)

    def _compare(self, job: ClaimedComparison, clock: Clock) -> None:
        began_at = clock.now()
        try:
            credential = open_credential(self._sealer, job.owner_subject, job.credential)
        except SealBroken:
            # Nothing is sent and nothing counts: the link stays held until the key opens it.
            logger.warning("a held link's token does not open with the key in use")
            self._retry(job, began_at, None)
            return
        try:
            self._provider.refresh(credential)
            records = self._events.comparable_records(job.owner_subject)
            tracked = self._events.read_owner_events(job.owner_subject)
            listed = self._provider.list_events(
                credential, self._environment, ends_after=COMPARISON_FLOOR
            )
        except GrantRefused:
            logger.info("a held link's grant was refused at its comparison; access lost")
            self._links.comparison_lost(job.job_id, job.link_id, job.credential, clock.now())
            return
        except ProviderUnavailable as unavailable:
            self._retry(job, clock.now(), unavailable.retry_after)
            return
        listed_at = clock.now()
        found = self._found(records, listed)
        if records and not found:
            logger.info("a relink comparison found none of %d confirmed events; the link stays "
                        "held", len(records))  # fmt: skip
            self._links.comparison_held(job.job_id)
            return
        if not self._links.still_held(job.link_id, job.credential):
            logger.info("a link was relinked or unlinked during its comparison; outcome discarded")
            return
        try:
            complete = self._polls.read_listed(credential, tracked, listed, listed_at)
        except GrantRefused:
            logger.info("a held link's grant was refused at its comparison; access lost")
            self._links.comparison_lost(job.job_id, job.link_id, job.credential, clock.now())
            return
        used = self._links.comparison_used(
            job.job_id,
            job.link_id,
            job.credential,
            clock.now(),
            used_at=began_at if complete else None,
        )
        if used:
            logger.info("a relink comparison found %d of %d confirmed events; the link is used",
                        found, len(records))  # fmt: skip
        else:
            logger.info("a link was relinked or unlinked during its comparison; outcome discarded")

    def _found(self, records: list[ComparedRecord], listed: list[ProviderEvent]) -> int:
        """How many of the owner's records the list holds under their identifier, each carrying
        its visit's marker in this environment."""
        markers = {event.event_id: event.marker for event in listed}
        return sum(
            1
            for record in records
            if record.event_id in markers
            and markers[record.event_id] == marker(self._environment, record.visit_id)
        )

    def _retry(
        self, job: ClaimedComparison, failed_at: datetime, retry_after: float | None
    ) -> None:
        attempts = job.attempts + 1
        asked = None if retry_after is None else timedelta(seconds=retry_after)
        self._links.retry_comparison(job.job_id, attempts, failed_at + retry_wait(attempts, asked))
        logger.info("a relink comparison was not answered at attempt %d", attempts)
