"""EKO-4-02 carriers: EKO-4-01's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, and the calls of the three change operations. Every value is synthetic (ADR-0005).
"""

from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko401 import conftest as eko401
from tests.runtime.eko401.conftest import visit_url, wall

pg = eko401.pg
clean = eko401.clean
stub = eko401.stub
clock = eko401.clock
make_app = eko401.make_app
browser_for = eko401.browser_for
clean_customers = eko401.clean_customers
crm = eko401.crm

DAY = "2026-11-30"
HELD = (409, {"detail": "visit held"})
CANCELLED = (409, {"detail": "visit cancelled"})


def change_body(
    start: tuple[str, str] = (DAY, "10:00"),
    end: tuple[str, str] = (DAY, "11:00"),
    **fields: Any,
) -> dict[str, Any]:
    """The whole visit as a change states it: its start, its end and, when given, its own
    address; never its customer or owner (D-1 A-5 A)."""
    return {"start": wall(*start), "end": wall(*end), **fields}


def times_body(
    start: tuple[str, str] = (DAY, "10:00"), end: tuple[str, str] = (DAY, "11:00")
) -> dict[str, Any]:
    return {"start": wall(*start), "end": wall(*end)}


def edit(browser: Browser, visit_id: str, body: Any) -> httpx.Response:
    return browser.send("PUT", visit_url(visit_id), json=body)


def reschedule(browser: Browser, visit_id: str, body: Any) -> httpx.Response:
    return browser.send("POST", f"{visit_url(visit_id)}/reschedule", json=body)


def cancel(browser: Browser, visit_id: str) -> httpx.Response:
    return browser.send("POST", f"{visit_url(visit_id)}/cancel")


def ok(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text[:500]
    shown: dict[str, Any] = response.json()
    return shown
