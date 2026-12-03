"""EKO-4-04 carriers: EKO-4-02's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name, the calls of the action operations and the readers of the stored action and
status-change rows. An action that no operation of this task can make (another owner's on a
customer, a planted stored status) is planted through SQL. Every value is synthetic (ADR-0005).
"""

import uuid
from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko402 import conftest as eko402
from tests.support.frontend_contract import (
    ACTION_KEYS,
    ACTION_STATUS_CHANGE_KEYS,
    ACTION_STATUSES,
    TRANSITION_REFUSED_DETAIL,
)
from tests.support.pg_instance import Postgres

pg = eko402.pg
clean = eko402.clean
stub = eko402.stub
clock = eko402.clock
make_app = eko402.make_app
browser_for = eko402.browser_for
clean_customers = eko402.clean_customers
crm = eko402.crm

ACTIONS = "/api/actions"
SORTED_ACTION_KEYS = sorted(ACTION_KEYS)
SORTED_CHANGE_KEYS = sorted(ACTION_STATUS_CHANGE_KEYS)
TO_DO, IN_PROGRESS, DONE, CANCELLED = ACTION_STATUSES
TRANSITION_REFUSED = (409, {"detail": TRANSITION_REFUSED_DETAIL})
# The glossary's transitions (ACT-2), as (stored, target); every other pair is refused.
ACCEPTED = frozenset(
    {
        (TO_DO, IN_PROGRESS),
        (TO_DO, DONE),
        (TO_DO, CANCELLED),
        (IN_PROGRESS, DONE),
        (IN_PROGRESS, CANCELLED),
        (IN_PROGRESS, TO_DO),
        (DONE, TO_DO),
        (CANCELLED, TO_DO),
    }
)
# A well-formed identifier that exists nowhere.
NOWHERE = "5a1e0404-0000-4000-8000-00000000dead"


def action_url(action_id: str) -> str:
    return f"{ACTIONS}/{action_id}"


def body(note_id: str, description: str = "Oddzwonić w sprawie nawozu", **fields: Any) -> Any:
    return {"note_id": note_id, "description": description, **fields}


def create(browser: Browser, payload: Any) -> httpx.Response:
    return browser.send("POST", ACTIONS, json=payload)


def created(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 201, response.text[:500]
    shown: dict[str, Any] = response.json()
    return shown


def created_id(response: httpx.Response) -> str:
    identifier: str = created(response)["id"]
    return identifier


def read(browser: Browser, action_id: str) -> httpx.Response:
    return browser.send("GET", action_url(action_id))


def every_action(browser: Browser) -> httpx.Response:
    return browser.send("GET", ACTIONS)


def of_note(browser: Browser, note_id: str) -> httpx.Response:
    return browser.send("GET", f"/api/notes/{note_id}/actions")


def of_customer(browser: Browser, customer_id: str) -> httpx.Response:
    return browser.send("GET", f"/api/customers/{customer_id}/actions")


def history(browser: Browser, action_id: str) -> httpx.Response:
    return browser.send("GET", f"{action_url(action_id)}/history")


def change(browser: Browser, action_id: str, status: Any) -> httpx.Response:
    return browser.send("POST", f"{action_url(action_id)}/status", json={"status": status})


def change_with(browser: Browser, action_id: str, payload: Any) -> httpx.Response:
    return browser.send("POST", f"{action_url(action_id)}/status", json=payload)


def edit(browser: Browser, action_id: str, payload: Any) -> httpx.Response:
    return browser.send("PUT", action_url(action_id), json=payload)


def ok(response: httpx.Response) -> dict[str, Any]:
    assert response.status_code == 200, response.text[:500]
    shown: dict[str, Any] = response.json()
    return shown


def items(response: httpx.Response) -> list[dict[str, Any]]:
    shown = ok(response)
    assert sorted(shown) == ["items"], shown.keys()
    found: list[dict[str, Any]] = shown["items"]
    return found


def ids(response: httpx.Response) -> set[str]:
    return {item["id"] for item in items(response)}


def own_note(browser: Browser, customer_id: str, text: str = "Notatka EKO-4-04") -> str:
    """A customer-level note the caller writes through the API (EKO-4-03)."""
    response = browser.send("POST", f"/api/customers/{customer_id}/notes", json={"text": text})
    assert response.status_code == 201, response.text[:500]
    identifier: str = response.json()["id"]
    return identifier


def visit_note(browser: Browser, visit_id: str, text: str = "Notatka z wizyty 404") -> str:
    response = browser.send("POST", f"/api/visits/{visit_id}/notes", json={"text": text})
    assert response.status_code == 201, response.text[:500]
    identifier: str = response.json()["id"]
    return identifier


def action_rows(pg: Postgres) -> list[str]:
    """Every action row, every column as text, in identifier order."""
    return [str(row) for (row,) in pg.rows("SELECT to_jsonb(a)::text FROM action a ORDER BY id")]


def raw_action(pg: Postgres, action_id: str) -> str:
    [(row,)] = pg.rows("SELECT to_jsonb(a)::text FROM action a WHERE id = %s", (action_id,))
    return str(row)


def change_rows(pg: Postgres, action_id: str | None = None) -> list[str]:
    """Every status-change row (of one action, when named), every column as text."""
    if action_id is None:
        rows = pg.rows("SELECT to_jsonb(c)::text FROM action_status_change c ORDER BY id")
    else:
        rows = pg.rows(
            "SELECT to_jsonb(c)::text FROM action_status_change c WHERE action_id = %s ORDER BY id",
            (action_id,),
        )
    return [str(row) for (row,) in rows]


def stored(pg: Postgres, action_id: str) -> dict[str, Any]:
    [row] = pg.rows(
        "SELECT note_id::text, customer_id::text, owner_subject, author_subject, description, "
        "due_date::text, status, by_manager, created_at FROM action WHERE id = %s",
        (action_id,),
    )
    keys = (
        "note_id", "customer_id", "owner_subject", "author_subject", "description", "due_date",
        "status", "by_manager", "created_at",
    )  # fmt: skip
    return dict(zip(keys, row, strict=True))


def action_count(pg: Postgres) -> int:
    return int(pg.rows("SELECT count(*) FROM action")[0][0])


def change_count(pg: Postgres) -> int:
    return int(pg.rows("SELECT count(*) FROM action_status_change")[0][0])


def plant_action(
    pg: Postgres,
    note_id: str,
    owner: str,
    author: str,
    *,
    status: str = TO_DO,
    due_date: str | None = None,
    description: str = "Akcja posadzona",
    by_manager: bool = False,
) -> str:
    """An action row written past the application, as revision 0013 holds one; its customer is
    its note's."""
    action_id = str(uuid.uuid4())
    pg.rows(
        "INSERT INTO action (id, note_id, customer_id, owner_subject, author_subject, "
        "description, due_date, status, by_manager, created_at) "
        "SELECT %s, n.id, n.customer_id, %s, %s, %s, %s, %s, %s, '2026-11-30T09:00:00Z' "
        "FROM note n WHERE n.id = %s RETURNING id",
        (action_id, owner, author, description, due_date, status, by_manager, note_id),
    )
    return action_id


def set_status(pg: Postgres, action_id: str, status: str) -> None:
    """A stored status planted past the application: what K-03's matrix starts from."""
    pg.rows("UPDATE action SET status = %s WHERE id = %s RETURNING id", (status, action_id))
