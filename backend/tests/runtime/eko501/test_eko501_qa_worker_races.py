"""EKO-5-01 K-04 and K-05, QA addition (fix round 1): the worker's guards against what changes
while it works.

- A check whose refresh is refused marks the link "access lost" only if the link still holds the
  token the check read: a relink made meanwhile wins (`_change_if_unchanged`, `token == seen`).
  The state alone cannot tell, because a relink leaves the state "linked".
- A claimed revocation job is leased: a second claim at the same instant gets nothing, and the
  job comes back once the lease has passed (a worker that died before reporting).
- A claim skips a job another worker holds locked instead of waiting for it (`SKIP LOCKED`).

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic.
"""

import threading
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import (
    ACCESS_LOST,
    LINKED,
    Links,
    link_of,
    linked,
    opened,
    status_of,
    stored_token,
    unlink,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime


class RefusedAfter:
    """The application's provider, but its refresh runs `meanwhile` and is then refused."""

    def __init__(self, real: Any, meanwhile: Callable[[], None]) -> None:
        self._real = real
        self._meanwhile = meanwhile

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def refresh(self, credential: str) -> None:
        from app.integrations.calendar import GrantRefused

        self._meanwhile()
        raise GrantRefused


def test_eko501_qa_k04_a_relink_during_a_refused_check_keeps_the_new_link(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-qa-old")
    links.clock.advance(minutes=2)

    def relink() -> None:
        linked(links, rep, refresh_token="rt-qa-new")

    links.worker_step(provider=RefusedAfter(links.app.state.calendar_provider, relink))

    found = link_of(links.pg, REP_A)
    assert found is not None and found["state"] == "linked" and found["lost_at"] is None
    sealed = stored_token(links.pg, REP_A)
    assert sealed is not None and opened(sealed, REP_A) == "rt-qa-new"
    assert status_of(rep) == LINKED


def test_eko501_qa_k04_contrast_the_same_refused_check_without_a_relink_loses_access(
    links: Links,
) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-qa-old")
    links.clock.advance(minutes=2)

    links.worker_step(provider=RefusedAfter(links.app.state.calendar_provider, lambda: None))

    found = link_of(links.pg, REP_A)
    assert found is not None and found["state"] == "access_lost" and found["token"] is None
    assert status_of(rep) == ACCESS_LOST


def pending_revocation(links: Links) -> Any:
    """One unlinked link whose revocation job is due 30 s after now; the store and that instant."""
    from app.data.calendar_links import CalendarLinkStore

    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-qa-pending")
    links.double.revoke_mode = gd.SERVER_ERROR
    assert unlink(rep).json()["access"] == "pending"
    return CalendarLinkStore(links.app.state.database), links.clock.now() + timedelta(seconds=30)


def test_eko501_qa_k05_a_claimed_revocation_is_leased(links: Links) -> None:
    from app.data.calendar_links import CLAIM_LEASE

    store, due = pending_revocation(links)

    first = store.claim_revocation(due)
    second = store.claim_revocation(due)

    assert first is not None
    assert second is None
    # Contrast: once the lease has passed, a worker that never reported gives the job back.
    again = store.claim_revocation(due + CLAIM_LEASE)
    assert again is not None and again.job_id == first.job_id


def test_eko501_qa_k05_a_claim_skips_a_job_another_worker_holds(links: Links) -> None:
    store, due = pending_revocation(links)
    claimed: list[Any] = []
    holder = links.pg.connect(autocommit=False)
    try:
        holder.execute("SELECT id FROM background_job FOR UPDATE").fetchall()
        worker = threading.Thread(target=lambda: claimed.append(store.claim_revocation(due)))
        worker.start()
        worker.join(timeout=5)
        waited = worker.is_alive()
    finally:
        holder.rollback()
        holder.close()
    worker.join(timeout=30)

    assert not waited, "the claim waited for the other worker's lock"
    assert claimed == [None]
    # Contrast: with the lock released, the same claim takes the job.
    assert store.claim_revocation(due) is not None
