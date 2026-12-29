"""EKO-4-11 carriers: EKO-5-04's, bound here by name, with a way to stop one operation inside its
own transaction while a second one starts. Every value is synthetic (ADR-0005)."""

import threading
import time
from collections.abc import Callable
from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko401.conftest import visit_url
from tests.runtime.eko502.conftest import Mirror
from tests.runtime.eko504 import conftest as eko504
from tests.runtime.eko504.conftest import WAIT_SECONDS, times_body
from tests.support.pg_instance import Postgres

pg = eko504.pg
clean = eko504.clean
stub = eko504.stub
clock = eko504.clock
make_app = eko504.make_app
browser_for = eko504.browser_for
clean_customers = eko504.clean_customers
clean_links = eko504.clean_links
double = eko504.double
mirror = eko504.mirror

HOLD_VISIT = "SELECT id FROM visit WHERE id = %s FOR UPDATE"
# Lets every read and row lock through and stops an insert, so a create stops after it stored its
# visit and before it commits.
HOLD_EVENT_INSERTS = "LOCK TABLE calendar_event IN SHARE MODE"


def _waiters(pg: Postgres) -> int:
    [(count,)] = pg.rows(
        "SELECT count(*) FROM pg_stat_activity WHERE usename = 'eko_app' "
        "AND wait_event_type = 'Lock'"
    )
    return int(count)


def interleaved(
    pg: Postgres,
    hold: str,
    params: tuple[Any, ...],
    first: Callable[[], Any],
    second: Callable[[], Any],
) -> tuple[Any, Any, bool]:
    """`first` started while a test transaction holds what `hold` locks, so it stops inside its own
    transaction; `second` started only once `first` waits; the hold released once `second` has
    returned or waits on a lock too. Both results, and whether `second` was still waiting then."""
    results: dict[int, Any] = {}

    def run(index: int, call: Callable[[], Any]) -> None:
        results[index] = call()

    threads = [
        threading.Thread(target=run, args=(0, first)),
        threading.Thread(target=run, args=(1, second)),
    ]

    def until(done: Callable[[], bool], what: str) -> None:
        deadline = time.monotonic() + WAIT_SECONDS
        while not done():
            assert time.monotonic() < deadline, what
            time.sleep(0.05)

    holder = pg.connect(autocommit=False)
    try:
        holder.execute(hold, params)
        threads[0].start()
        until(lambda: _waiters(pg) >= 1, "the first call did not stop on the held lock")
        threads[1].start()
        until(
            lambda: not threads[1].is_alive() or _waiters(pg) >= 2,
            "the second call neither returned nor waited on a lock",
        )
        waited = threads[1].is_alive()
    finally:
        holder.commit()
        holder.close()
    for thread in threads:
        thread.join(WAIT_SECONDS)
    assert sorted(results) == [0, 1], "a call did not return"
    return results[0], results[1], waited


def archive_call(manager: Browser, customer_id: str) -> httpx.Response:
    return manager.send("POST", f"/api/customers/{customer_id}/archive")


def reassign_call(manager: Browser, customer_id: str, target: str) -> httpx.Response:
    body = {"customer_ids": [customer_id], "target": target}
    return manager.send("POST", "/api/customers/reassign", json=body)


def edit_call(
    browser: Browser, visit_id: str, start: tuple[str, str], end: tuple[str, str]
) -> httpx.Response:
    return browser.send("PUT", visit_url(visit_id), json=times_body(start, end))


def visits_of(pg: Postgres, customer_id: str) -> list[tuple[str, bool]]:
    """Each visit of the customer and whether it is cancelled."""
    rows = pg.rows(
        "SELECT id::text, cancelled FROM visit WHERE customer_id = %s ORDER BY 1", (customer_id,)
    )
    return [(str(row[0]), bool(row[1])) for row in rows]


def sent_for(mirror: Mirror, visit_id: str) -> list[Any]:
    return eko504.requests_naming(mirror.calendar, visit_id)
