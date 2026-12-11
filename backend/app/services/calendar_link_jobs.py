"""The worker's calendar jobs (EKO-5-01; ADR-0006 *Background work*, *Token storage*, *Retry*;
the EKO-5-01 ADR-0006 addendum draft, sections 4 and 5; C-2 A, C-4 A).

One pass, at the injected instant:

- purges link transactions no completion consumed, 10 minutes after their creation;
- tries the key in use again on links lost because their token did not open, and restores each
  one it now opens (ADR-0006-C3); nothing is sent for them;
- checks each link in state "linked" at least every 2 minutes by a refresh: a refresh the provider
  refuses as an invalid grant makes the link "access lost" and deletes its token; a token the key
  in use cannot open makes it "access lost" and is kept; any other failure changes nothing and the
  check runs again after the interval. "Unlinked" and "access lost" links are never checked;
- retries each due revocation job (30 s, doubling up to 15 minutes, then every 15 minutes, at
  least as long as the provider asked), and removes the link and its job once the provider
  confirms or answers that the grant is gone.

Log lines carry counts and outcomes only: no subject, token or provider message, and no
correlation (worker lines carry none).
"""

import logging
import uuid
from datetime import datetime, timedelta

from app.core.crypto import SealBroken, Sealer
from app.data.calendar_links import CalendarLinkStore, ClaimedRevocation, WorkingLink
from app.data.sessions import StorageUnavailable
from app.domain.calendar_link import CHECK_INTERVAL, TRANSACTION_VALIDITY, retry_wait
from app.integrations.calendar import CalendarProvider, GrantRefused, ProviderUnavailable
from app.services.calendar_link import open_credential

logger = logging.getLogger(__name__)

MAX_WAIT_SECONDS = 60.0
MIN_WAIT_SECONDS = 0.1
RETRY_SECONDS = 10.0
# Revocations retried in one pass at most; the rest wait for the next pass.
REVOCATIONS_PER_PASS = 20


class LinkJobs:
    def __init__(
        self, store: CalendarLinkStore, provider: CalendarProvider, sealer: Sealer
    ) -> None:
        self._store = store
        self._provider = provider
        self._sealer = sealer
        # The last check attempted per link in this process: a failed check is not retried
        # before the interval passes. Held in memory only, never on the link row (Q-A4 A).
        self._attempted: dict[uuid.UUID, datetime] = {}

    def run_once(self, now: datetime) -> float:
        """One pass; the seconds to wait before the next."""
        try:
            self._purge(now)
            self._restore(now)
            links = self._check(now)
            self._revocations(now)
            return self._wait(now, links)
        except StorageUnavailable:
            return RETRY_SECONDS

    def _purge(self, now: datetime) -> None:
        purged = self._store.purge_transactions(now - TRANSACTION_VALIDITY)
        if purged:
            logger.info("purged %d expired link transactions", purged)

    def _restore(self, now: datetime) -> None:
        for link in self._store.lost_with_credential():
            try:
                open_credential(self._sealer, link.owner_subject, link.credential)
            except SealBroken:
                continue
            self._store.mark_restored(link.id, link.credential, now)
            logger.info("a link whose token opens again is restored")

    def _due(self, link: WorkingLink) -> datetime:
        attempted = self._attempted.get(link.id)
        basis = link.checked_at if attempted is None else max(link.checked_at, attempted)
        return basis + CHECK_INTERVAL

    def _check(self, now: datetime) -> list[WorkingLink]:
        links = self._store.working_links()
        known = {link.id for link in links}
        self._attempted = {k: v for k, v in self._attempted.items() if k in known}
        for link in links:
            if self._due(link) > now:
                continue
            self._attempted[link.id] = now
            self._check_one(link, now)
        return self._store.working_links()

    def _check_one(self, link: WorkingLink, now: datetime) -> None:
        try:
            credential = open_credential(self._sealer, link.owner_subject, link.credential)
        except SealBroken:
            logger.warning("a link's token does not open with the key in use; access lost")
            self._store.mark_lost(link.id, link.credential, now, keep=True)
            return
        try:
            self._provider.refresh(credential)
        except GrantRefused:
            logger.info("a link's grant was refused at its check; access lost")
            self._store.mark_lost(link.id, link.credential, now, keep=False)
            return
        except ProviderUnavailable:
            return
        self._store.mark_checked(link.id, link.credential, now)

    def _revocations(self, now: datetime) -> None:
        for _ in range(REVOCATIONS_PER_PASS):
            job = self._store.claim_revocation(now)
            if job is None:
                return
            self._revoke(job, now)

    def _revoke(self, job: ClaimedRevocation, now: datetime) -> None:
        if job.credential is None or job.owner_subject is None:
            self._store.finish_revocation(job.job_id, job.link_id)
            return
        try:
            credential = open_credential(self._sealer, job.owner_subject, job.credential)
        except SealBroken:
            logger.warning("an unlinked token does not open with the key in use; it is deleted")
            self._store.finish_revocation(job.job_id, job.link_id)
            return
        try:
            self._provider.revoke(credential)
        except GrantRefused:
            pass
        except ProviderUnavailable as unavailable:
            attempts = job.attempts + 1
            asked = (
                None
                if unavailable.retry_after is None
                else timedelta(seconds=unavailable.retry_after)
            )
            self._store.retry_revocation(job.job_id, attempts, now + retry_wait(attempts, asked))
            logger.info("a revocation was not confirmed at attempt %d", attempts)
            return
        self._store.finish_revocation(job.job_id, job.link_id)
        logger.info("a revocation was confirmed; the link is removed")

    def _wait(self, now: datetime, links: list[WorkingLink]) -> float:
        upcoming = self._store.upcoming()
        instants = [self._due(link) for link in links]
        if upcoming.job_due_at is not None:
            instants.append(upcoming.job_due_at)
        if upcoming.transaction_created_at is not None:
            instants.append(upcoming.transaction_created_at + TRANSACTION_VALIDITY)
        if not instants:
            return MAX_WAIT_SECONDS
        seconds = (min(instants) - now).total_seconds()
        return max(MIN_WAIT_SECONDS, min(MAX_WAIT_SECONDS, seconds))
