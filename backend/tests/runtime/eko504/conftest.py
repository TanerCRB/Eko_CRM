"""EKO-5-04 carriers: EKO-5-03's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's, the Google
test double with one primary calendar per grant, the worker's visit-job pass and its calendar
poll), bound here by name, with the owner's decision on an Awaiting-decision visit and the prompt
read, called as the SPA calls them, and readers of every row a decision may or may not touch.
Every value is synthetic (ADR-0005).

A visit reaches Awaiting decision only the way EKO-5-03 puts it there: planned and mirrored, its
event deleted at the double, and the owner's calendar polled.
"""

import json
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko401.conftest import visit_url
from tests.runtime.eko501 import conftest as eko501
from tests.runtime.eko502.conftest import Mirror, make_customer, plan, records
from tests.runtime.eko503 import conftest as eko503
from tests.runtime.eko503.conftest import awaiting, poll, state_of
from tests.support import google_double as gd
from tests.support.pg_instance import Postgres

pg = eko503.pg
clean = eko503.clean
stub = eko503.stub
clock = eko503.clock
make_app = eko503.make_app
browser_for = eko503.browser_for
clean_customers = eko503.clean_customers
clean_links = eko503.clean_links
double = eko503.double
mirror = eko503.mirror

PROMPT = "/api/visits/awaiting-decision"
NOT_AWAITING = (409, {"detail": "not awaiting decision"})
NOT_PERMITTED = (403, {"detail": "not permitted"})
NOT_FOUND = (404, {"detail": "not found"})
RESTORE_FIRST = (409, {"detail": "restore it first"})
ROW_LOCK_WAITS = ("transactionid", "tuple")
# A day after the default visit (2026-11-30, 10:00 to 11:00 Warsaw) has ended.
AFTER_THE_END = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
WAIT_SECONDS = 30


def times_body(start: tuple[str, str], end: tuple[str, str]) -> dict[str, Any]:
    return {"start": {"date": start[0], "time": start[1]}, "end": {"date": end[0], "time": end[1]}}


def decide_reschedule(
    browser: Browser,
    visit_id: str,
    start: tuple[str, str] = ("2026-12-02", "09:00"),
    end: tuple[str, str] = ("2026-12-02", "10:30"),
    **kwargs: Any,
) -> httpx.Response:
    payload = kwargs.pop("json", times_body(start, end))
    return browser.send(
        "POST", f"{visit_url(visit_id)}/decision/reschedule", json=payload, **kwargs
    )


def decide_cancel(browser: Browser, visit_id: str, **kwargs: Any) -> httpx.Response:
    return browser.send("POST", f"{visit_url(visit_id)}/decision/cancel", **kwargs)


def prompt(browser: Browser) -> httpx.Response:
    return browser.send("GET", PROMPT)


def prompted_ids(browser: Browser) -> list[str]:
    response = prompt(browser)
    assert response.status_code == 200, response.text[:300]
    return [item["id"] for item in response.json()["items"]]


def answer(response: httpx.Response) -> tuple[int, Any]:
    return response.status_code, response.json()


def linked(mirror: Mirror, subject: str, roles: list[str], grant: str) -> Browser:
    browser = mirror.login(subject, roles)
    mirror.link(browser, grant)
    return browser


def deleted_in_google(
    mirror: Mirror,
    owner: Browser,
    grant: str,
    customer_id: str | None = None,
    start: tuple[str, str] = ("2026-11-30", "10:00"),
    end: tuple[str, str] = ("2026-11-30", "11:00"),
) -> tuple[str, str]:
    """A visit of `owner` planned, mirrored, its event deleted at the double and the calendar
    polled, so it is Awaiting decision: the visit and its deleted event's identifier. The double's
    request log is then cleared."""
    chosen = customer_id if customer_id is not None else make_customer(owner)
    visit_id = plan(owner, chosen, start=start, end=end)
    mirror.run()
    [first] = records(mirror.pg, visit_id)
    assert first["state"] == "confirmed", first
    mirror.clock.advance(minutes=2)
    mirror.calendar.remove(grant, first["event_id"])
    poll(mirror)
    assert awaiting(mirror, visit_id) is True
    assert state_of(owner, visit_id) == "awaiting_decision"
    mirror.calendar.forget()
    return visit_id, str(first["event_id"])


def after_the_end(mirror: Mirror, subject: str, roles: list[str]) -> Browser:
    """The clock moved past the default visit's end; a new session, as the earlier one expired."""
    mirror.clock.at = AFTER_THE_END
    return mirror.login(subject, roles)


def drain(mirror: Mirror, passes: int = 3) -> None:
    for _ in range(passes):
        mirror.run()


def visit_row(pg: Postgres, visit_id: str) -> str:
    [row] = pg.rows("SELECT to_jsonb(v)::text FROM visit v WHERE id = %s", (visit_id,))
    return str(row[0])


def visit_values(pg: Postgres, visit_id: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(visit_row(pg, visit_id))
    return loaded


def visit_rows_except(pg: Postgres, visit_id: str) -> list[str]:
    return [str(r[0]) for r in pg.rows(
        "SELECT to_jsonb(v)::text FROM visit v WHERE id <> %s ORDER BY 1", (visit_id,)
    )]  # fmt: skip


def record_rows(pg: Postgres, visit_id: str) -> list[str]:
    return [str(r[0]) for r in pg.rows(
        "SELECT to_jsonb(e)::text FROM calendar_event e WHERE visit_id = %s ORDER BY 1",
        (visit_id,),
    )]  # fmt: skip


def record_rows_except(pg: Postgres, visit_id: str) -> list[str]:
    return [str(r[0]) for r in pg.rows(
        "SELECT to_jsonb(e)::text FROM calendar_event e WHERE visit_id <> %s ORDER BY 1",
        (visit_id,),
    )]  # fmt: skip


def job_rows(pg: Postgres) -> list[str]:
    return [str(r[0]) for r in pg.rows(
        "SELECT to_jsonb(j)::text FROM background_job j ORDER BY 1"
    )]  # fmt: skip


def job_rows_except(pg: Postgres, visit_id: str) -> list[str]:
    return [str(r[0]) for r in pg.rows(
        "SELECT to_jsonb(j)::text FROM background_job j WHERE NOT EXISTS (SELECT 1 FROM "
        "calendar_event e WHERE e.id = j.record_id AND e.visit_id = %s) ORDER BY 1",
        (visit_id,),
    )]  # fmt: skip


def stored(pg: Postgres, visit_id: str) -> dict[str, Any]:
    """Everything a refused decision must leave as it was: the visit row, its event records, the
    whole job queue and its flag row."""
    return {
        "visit": visit_row(pg, visit_id),
        "records": record_rows(pg, visit_id),
        "jobs": job_rows(pg),
        "flag": [str(r[0]) for r in pg.rows(
            "SELECT to_jsonb(s)::text FROM visit_calendar_sync s WHERE visit_id = %s",
            (visit_id,),
        )],
    }  # fmt: skip


def owned_rows(pg: Postgres) -> dict[str, list[str]]:
    tables = ("customer", "customer_contact", "note", "action", "action_status_change",
              "visit_calendar_transfer")  # fmt: skip
    return {table: eko501.rows_of(pg, table) for table in tables}


def requests_naming(calendar: gd.Calendar, value: str) -> list[gd.CalendarRequest]:
    return [r for r in calendar.all() if value in r.wire()]


def waiting_on_rows(pg: Postgres, at_least: int) -> None:
    """Until `at_least` application backends wait on a row lock."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        [(count,)] = pg.rows(
            "SELECT count(*) FROM pg_stat_activity WHERE usename = 'eko_app' "
            "AND wait_event_type = 'Lock' AND wait_event = ANY(%s)",
            (list(ROW_LOCK_WAITS),),
        )
        if count >= at_least:
            return
        time.sleep(0.05)
    raise AssertionError(f"fewer than {at_least} application backends waited on a row lock")


def _row_lock_waiters(pg: Postgres) -> int:
    [(count,)] = pg.rows(
        "SELECT count(*) FROM pg_stat_activity WHERE usename = 'eko_app' "
        "AND wait_event_type = 'Lock' AND wait_event = ANY(%s)",
        (list(ROW_LOCK_WAITS),),
    )
    return int(count)


def behind(
    pg: Postgres,
    held_visit_id: str,
    first: Callable[[], httpx.Response],
    second: Callable[[], httpx.Response],
) -> tuple[httpx.Response, httpx.Response, bool]:
    """`first` started while a test transaction holds the visit row `held_visit_id`, so it stops
    on that row inside its own transaction; `second` started only once `first` waits there; the
    row released once `second` has returned or waits on a row lock too. Both answers, and whether
    `second` was still waiting when the row was released."""
    holder = pg.connect(autocommit=False)
    holder.execute("SELECT id FROM visit WHERE id = %s FOR UPDATE", (held_visit_id,))
    answers: list[httpx.Response | None] = [None, None]

    def run(index: int, call: Callable[[], httpx.Response]) -> None:
        answers[index] = call()

    threads = [
        threading.Thread(target=run, args=(0, first)),
        threading.Thread(target=run, args=(1, second)),
    ]
    waited = False
    try:
        threads[0].start()
        waiting_on_rows(pg, 1)
        threads[1].start()
        deadline = time.monotonic() + WAIT_SECONDS
        while threads[1].is_alive():
            if _row_lock_waiters(pg) >= 2:
                waited = True
                break
            if time.monotonic() >= deadline:
                raise AssertionError("the second call neither returned nor waited on a row lock")
            time.sleep(0.05)
    finally:
        holder.commit()
        holder.close()
    for thread in threads:
        thread.join(WAIT_SECONDS)
    first_answer, second_answer = answers
    assert first_answer is not None and second_answer is not None, "a call did not return"
    return first_answer, second_answer, waited


def at_once(
    pg: Postgres, visit_id: str, calls: list[Callable[[], httpx.Response]]
) -> list[httpx.Response]:
    """The calls started together while a test transaction holds the visit row, released only
    once every one of them waits on it, so they reach the row at the same time."""
    holder = pg.connect(autocommit=False)
    holder.execute("SELECT id FROM visit WHERE id = %s FOR UPDATE", (visit_id,))
    answers: list[httpx.Response | None] = [None] * len(calls)

    def run(index: int) -> None:
        answers[index] = calls[index]()

    threads = [threading.Thread(target=run, args=(i,)) for i in range(len(calls))]
    try:
        for thread in threads:
            thread.start()
        waiting_on_rows(pg, len(calls))
    finally:
        holder.commit()
        holder.close()
    for thread in threads:
        thread.join(WAIT_SECONDS)
    assert all(found is not None for found in answers), "a call did not return"
    return [found for found in answers if found is not None]
