"""EKO-4-03 carriers: EKO-4-02's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, the calls of the five note operations and the readers of the stored note rows. A
visit or a note that no operation of this task can make is planted through SQL. Every value is
synthetic (ADR-0005).
"""

import uuid
from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko402 import conftest as eko402
from tests.support.pg_instance import Postgres

pg = eko402.pg
clean = eko402.clean
stub = eko402.stub
clock = eko402.clock
make_app = eko402.make_app
browser_for = eko402.browser_for
clean_customers = eko402.clean_customers
crm = eko402.crm

NOTE_KEYS = [
    "author_name",
    "authored_by_caller",
    "by_manager",
    "created_at",
    "customer_id",
    "id",
    "text",
    "visit_id",
]
# Every column of the note table as revision 0012 creates it.
NOTE_COLUMNS = (
    "id", "customer_id", "visit_id", "author_subject", "text", "by_manager", "created_at",
)  # fmt: skip
# A well-formed identifier that exists nowhere.
NOWHERE = "5a1e0403-0000-4000-8000-00000000dead"


def visit_notes_url(visit_id: str) -> str:
    return f"/api/visits/{visit_id}/notes"


def customer_notes_url(customer_id: str) -> str:
    return f"/api/customers/{customer_id}/notes"


def note_url(note_id: str) -> str:
    return f"/api/notes/{note_id}"


def add_to_visit(browser: Browser, visit_id: str, body: Any) -> httpx.Response:
    return browser.send("POST", visit_notes_url(visit_id), json=body)


def add_to_customer(browser: Browser, customer_id: str, body: Any) -> httpx.Response:
    return browser.send("POST", customer_notes_url(customer_id), json=body)


def edit_note(browser: Browser, note_id: str, body: Any) -> httpx.Response:
    return browser.send("PUT", note_url(note_id), json=body)


def visit_notes(browser: Browser, visit_id: str) -> httpx.Response:
    return browser.send("GET", visit_notes_url(visit_id))


def customer_notes(browser: Browser, customer_id: str) -> httpx.Response:
    return browser.send("GET", customer_notes_url(customer_id))


def added(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 201, response.text[:500]
    shown: dict[str, Any] = response.json()
    return shown


def added_id(response: httpx.Response) -> str:
    identifier: str = added(response)["id"]
    return identifier


def listed(response: httpx.Response) -> list[dict[str, Any]]:
    assert response.status_code == 200, response.text[:500]
    body = response.json()
    assert sorted(body) == ["items"], body.keys()
    found: list[dict[str, Any]] = body["items"]
    return found


def listed_ids(response: httpx.Response) -> list[str]:
    return [item["id"] for item in listed(response)]


def note_rows(pg: Postgres) -> list[str]:
    """Every note row, every column as text, in identifier order: what "row-for-row" compares."""
    return [str(row) for (row,) in pg.rows("SELECT to_jsonb(n)::text FROM note n ORDER BY id")]


def raw_note_row(pg: Postgres, note_id: str) -> str:
    [(row,)] = pg.rows("SELECT to_jsonb(n)::text FROM note n WHERE id = %s", (note_id,))
    return str(row)


def stored_note(pg: Postgres, note_id: str) -> dict[str, Any]:
    [row] = pg.rows(
        "SELECT id::text, customer_id::text, visit_id::text, author_subject, text, by_manager, "
        "created_at FROM note WHERE id = %s",
        (note_id,),
    )
    return dict(zip(NOTE_COLUMNS, row, strict=True))


def note_count(pg: Postgres) -> int:
    return int(pg.rows("SELECT count(*) FROM note")[0][0])


def set_display_name(pg: Postgres, subject: str, name: str | None) -> None:
    """The display-name copy's name of a subject that has logged in, rewritten in place."""
    pg.rows(
        "UPDATE staff_display_name SET display_name = %s WHERE subject = %s RETURNING subject",
        (name, subject),
    )


def drop_display_name_copy(pg: Postgres, subject: str) -> None:
    pg.rows("DELETE FROM staff_display_name WHERE subject = %s RETURNING subject", (subject,))


def plant_note(
    pg: Postgres,
    author: str,
    customer_id: str,
    text: str,
    visit_id: str | None = None,
    by_manager: bool = False,
) -> str:
    """A note row written past the application, as revision 0012 holds one."""
    note_id = str(uuid.uuid4())
    pg.rows(
        "INSERT INTO note (id, customer_id, visit_id, author_subject, text, by_manager, "
        "created_at) VALUES (%s, %s, %s, %s, %s, %s, '2026-11-30T09:00:00Z') RETURNING id",
        (note_id, customer_id, visit_id, author, text, by_manager),
    )
    return note_id
