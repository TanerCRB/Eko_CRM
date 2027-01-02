"""The worker's calendar poll: changes made in the owner's calendar back into the app (EKO-5-03;
VIS-4, VIS-5, VIS-6, VIS-9, VIS-11; ADR-0006 *Change detection*, *Conflict rule*, *Recognising the
application's events*; the EKO-5-03 addendum draft, sections 2 to 9; C-2 A, Q-7 A).

Each working ("linked") link is polled at least every 2 minutes, and at once when its owner opened
a page (a page-open read the backend queued; at most one per owner in any 30 seconds). A poll is
also the link check of EKO-5-01 (section 5): it starts with the refresh the check made; a refresh
refused as an invalid grant makes the link "access lost" and deletes its token, a token the key in
use cannot open makes it "access lost" and keeps it, and every other failure changes no link and
no visit. Then it lists the live events carrying this environment's key and ending after the
poll's instant less one day, every page of that window, and compares them with the owner's
confirmed events:

- an event is the application's only when its identifier is the one stored for a visit of the
  calendar's own owner and it carries that visit's marker in this environment; any other listed
  event (unmarked, another environment's, a twin, another owner's, an orphan) is never changed,
  deleted or read again (K-01; sections 3 and 8);
- only a Planned visit takes a change (section 2): a start or end change made in the calendar is
  applied, unless the application's pending change is as late or later (a tie goes to the
  application) or the read shows the application's own write; a start change sets Moved; a time
  the visit cannot hold (all-day, or an end not after the start) is written back by an update job;
- a confirmed event missing from the list is read directly: only an answer "deleted or absent"
  under the working link puts the visit into Awaiting decision; a live one is applied as listed and
  rewritten once so that it carries the environment key, unless the change it held took the visit
  out of Planned (its event ended outside the window); a failed read changes nothing.

A successful poll sets the instant the link was last used successfully, the instant the link-status
read reports. Polls of different links run side by side, so a link whose requests hang delays no
other; nothing here runs inside a visit job, so no poll delays a job's first attempt. Log lines
carry counts and outcomes only: never a subject, a customer value, an event identifier, a token or
a provider message.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime

from app.core.clock import Clock
from app.core.crypto import SealBroken, Sealer
from app.data.calendar_events import Applied, CalendarEventStore, TrackedEvent
from app.data.calendar_links import CalendarLinkStore, WorkingLink
from app.data.sessions import StorageUnavailable
from app.domain.calendar_events import LIST_WINDOW, holdable, marker, provider_time_change
from app.domain.calendar_link import CHECK_INTERVAL, READ_LIMIT
from app.domain.visits import VisitState, state_at
from app.integrations.calendar import (
    CalendarProvider,
    EventExists,
    EventRejected,
    GrantRefused,
    ProviderEvent,
    ProviderUnavailable,
    VersionRefused,
)
from app.services.calendar_link import open_credential

logger = logging.getLogger(__name__)

# How often the loop looks for a due poll or a page-open request.
WAKE_SECONDS = 2.0
MIN_WAIT_SECONDS = 0.1
RETRY_SECONDS = 10.0
# Polls of different links run side by side (the addendum draft, section 5).
PARALLEL_POLLS = 4


class CalendarPolls:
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
        self._lock = threading.Lock()
        # The last poll attempted per link in this process: a failed poll waits the interval too.
        # Held in memory only, never on the link row (as the EKO-5-01 check held it).
        self._attempted: dict[uuid.UUID, datetime] = {}
        # Records whose event was rewritten to carry the environment key, once per process.
        self._rewritten: set[uuid.UUID] = set()

    # Passes ------------------------------------------------------------------------------------

    def run_once(self, now: datetime) -> float:
        """Every due poll at `now`, in turn; the seconds to wait before the next."""
        try:
            for link in self._due(now, frozenset()):
                self._poll(link, now)
            return self._wait(now)
        except StorageUnavailable:
            return RETRY_SECONDS

    def serve(self, stop: threading.Event, clock: Clock, first_after: float = 0.0) -> None:
        """The worker's poll loop: every `WAKE_SECONDS` it starts each due poll in a pool, one poll
        of a link at a time. Any failure of a pass is logged by its type and the loop goes on.
        Returns once `stop` is set and its polls have ended."""
        busy: dict[uuid.UUID, Future[None]] = {}
        guard = threading.Lock()

        def release(link_id: uuid.UUID) -> Callable[[Future[None]], None]:
            def done(_: Future[None]) -> None:
                with guard:
                    busy.pop(link_id, None)

            return done

        with ThreadPoolExecutor(max_workers=PARALLEL_POLLS) as pool:
            if stop.wait(first_after):
                return
            while not stop.is_set():
                try:
                    with guard:
                        taken = frozenset(busy)
                    for link in self._due(clock.now(), taken)[: PARALLEL_POLLS - len(taken)]:
                        future = pool.submit(self._poll_now, link, clock)
                        with guard:
                            busy[link.id] = future
                        future.add_done_callback(release(link.id))
                except StorageUnavailable:
                    logger.info("calendar polls wait for the database; the next pass tries again")
                except Exception:
                    # The process formatter writes the exception's type and place only.
                    logger.error("a calendar-poll pass failed; the loop goes on", exc_info=True)
                stop.wait(WAKE_SECONDS)

    def _poll_now(self, link: WorkingLink, clock: Clock) -> None:
        try:
            self._poll(link, clock.now())
        except StorageUnavailable:
            logger.warning("a calendar poll could not record its outcome")
        except Exception:
            logger.error("a calendar poll failed", exc_info=True)

    def _due(self, now: datetime, busy: frozenset[uuid.UUID]) -> list[WorkingLink]:
        links = self._links.working_links()
        requested = self._links.requested_reads(now)
        with self._lock:
            known = {link.id for link in links}
            self._attempted = {k: v for k, v in self._attempted.items() if k in known}
        return [
            link
            for link in links
            if link.id not in busy and (link.id in requested or self._next(link) <= now)
        ]

    def _next(self, link: WorkingLink) -> datetime:
        with self._lock:
            attempted = self._attempted.get(link.id)
        basis = link.checked_at if attempted is None else max(link.checked_at, attempted)
        return basis + CHECK_INTERVAL

    def _wait(self, now: datetime) -> float:
        links = self._links.working_links()
        if not links:
            return WAKE_SECONDS
        seconds = (min(self._next(link) for link in links) - now).total_seconds()
        return max(MIN_WAIT_SECONDS, min(WAKE_SECONDS, seconds))

    # One poll ----------------------------------------------------------------------------------

    def _poll(self, link: WorkingLink, now: datetime) -> None:
        with self._lock:
            self._attempted[link.id] = now
        try:
            if self._read(link, now):
                self._links.mark_checked(link.id, link.credential, now)
        finally:
            # A page-open request made before this poll is carried out, whatever its outcome.
            self._links.read_carried_out(link.id, now, READ_LIMIT)

    def _read(self, link: WorkingLink, now: datetime) -> bool:
        """Whether the poll completed: the refresh, the list and every direct read answered."""
        try:
            credential = open_credential(self._sealer, link.owner_subject, link.credential)
        except SealBroken:
            logger.warning("a link's token does not open with the key in use; access lost")
            self._links.mark_lost(link.id, link.credential, now, keep=True)
            return False
        try:
            self._provider.refresh(credential)
            tracked = self._events.read_owner_events(link.owner_subject)
            listed = self._provider.list_events(
                credential, self._environment, ends_after=now - LIST_WINDOW
            )
            return self._compare(credential, tracked, listed, now)
        except GrantRefused:
            logger.info("a link's grant was refused at its poll; access lost")
            self._links.mark_lost(link.id, link.credential, now, keep=False)
            return False
        except ProviderUnavailable:
            logger.info("a calendar poll was not answered; the next one reads again")
            return False

    def read_listed(
        self,
        credential: str,
        tracked: list[TrackedEvent],
        listed: list[ProviderEvent],
        now: datetime,
    ) -> bool:
        """A poll's work on a list already read under `credential`: what a relink comparison does
        before it uses the link (EKO-5-05, C-7 A on #379). Whether every direct read answered; a
        refused grant raises `GrantRefused`."""
        return self._compare(credential, tracked, listed, now)

    def _compare(
        self,
        credential: str,
        tracked: list[TrackedEvent],
        listed: list[ProviderEvent],
        now: datetime,
    ) -> bool:
        by_identifier = {event.event_id: event for event in listed}
        complete = True
        applied = deleted = 0
        for event in tracked:
            if not self._takes_changes(event, now):
                continue
            found = by_identifier.get(event.event_id)
            if found is not None:
                # Listed under the stored identifier: taken only with this visit's marker; an event
                # carrying another is never changed, read again or counted as a deletion.
                if found.marker == self._marker(event):
                    applied += self._apply(event, found, now)
                continue
            try:
                found = self._provider.read_event(credential, event.event_id)
            except (ProviderUnavailable, EventRejected, EventExists, VersionRefused):
                complete = False
                continue
            if found is None or found.cancelled:
                if self._events.record_awaiting_decision(event.visit_id, event.record_id, now):
                    deleted += 1
                continue
            if found.marker != self._marker(event):
                continue
            # Applied before the rewrite is queued: that update's instant must not win.
            taken = self._apply(event, found, now)
            applied += taken
            if taken and found.ends_at <= now:
                # Outside the list's window and no longer Planned: never compared again, so there
                # is nothing to rewrite (the amendment of 2026-12-14, R-03).
                continue
            self._rewrite_once(event, now)
        if applied or deleted:
            logger.info("a calendar poll applied %d changes and found %d deletions", applied,
                        deleted)  # fmt: skip
        return complete

    def _takes_changes(self, event: TrackedEvent, now: datetime) -> bool:
        """A Planned visit, still its record's owner's and its event not due for removal."""
        state = state_at(event.ends_at, now, event.cancelled, event.awaiting_decision)
        return event.takes_changes and state is VisitState.PLANNED

    def _apply(self, event: TrackedEvent, found: ProviderEvent, now: datetime) -> bool:
        if not provider_time_change(
            found.starts_at, found.ends_at, found.updated_at,
            event.synced_starts_at, event.synced_ends_at, event.written_updated_at,
            event.sending_starts_at, event.sending_ends_at,
        ):  # fmt: skip
            return False
        if not holdable(found.starts_at, found.ends_at, found.all_day):
            # The application's values go back to the event, conditional on the version the
            # update job reads; a job already left does the same.
            self._events.queue_update(event.record_id, now)
            return False
        outcome = self._events.apply_provider_times(
            event.visit_id, event.record_id, found.starts_at, found.ends_at, found.updated_at,
            now, event.seen,
        )  # fmt: skip
        return outcome is Applied.APPLIED

    def _rewrite_once(self, event: TrackedEvent, now: datetime) -> None:
        """An event missing from the list but live: written before the environment key existed.
        One update, once per process, sends the values the application already holds."""
        with self._lock:
            if event.record_id in self._rewritten:
                return
            self._rewritten.add(event.record_id)
        if self._events.queue_update(event.record_id, now):
            logger.info("an event without the environment key is queued to be rewritten")

    def _marker(self, event: TrackedEvent) -> str:
        return marker(self._environment, event.visit_id)
