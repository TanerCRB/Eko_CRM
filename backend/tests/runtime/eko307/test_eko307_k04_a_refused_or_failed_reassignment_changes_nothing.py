"""EKO-3-07 K-04 (C-2 A, C-3 A, G-5 A, G-9 A; the accepted draft's section 1 and 2, restating
ADR-0003-C37 and the copy rule of 2026-11-22): a refused or failed reassignment changes nothing,
single or bulk, and the staff display-name copy's `rep` item alone decides whether a target is
accepted.

Every request here is a manager's. The answers come in the draft's order: the body (422, repeating
no submitted value), the target (409, one fixed detail for every refused target), the customers (the
missing-customer answer). A database error is planted with a trigger on the second customer's row,
on any visit write and on the first event-record insert; the same request sent again once the
trigger is gone applies each effect once. Runtime, on real PostgreSQL and the OIDC stub; every value
is synthetic.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    Crm,
)
from tests.runtime.eko307.conftest import (
    NOT_FOUND,
    NOW,
    NOWHERE,
    NOWHERE_TOO,
    REP_D,
    TARGET_REFUSED,
    answer,
    moved,
    owners,
    plant_holdings,
    queued,
    reassign,
    reassign_raw,
    snapshot,
    status_and_json,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

MALFORMED_ID = "nie-uuid-k04r307"
# A subject holding `rep` in Keycloak that has never logged in: the application has no copy of it.
NEVER_LOGGED_IN = "5a1e0307-0000-4000-8000-0000000000e7"


class Scene:
    """Rep A's X and Y, each holding future visits and open actions; A, B, D, the manager, an
    administrator-only caller and a caller holding both rep and manager have logged in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        crm.login(REP_D, ["rep"])
        crm.login(ADMINISTRATOR, ["administrator"])
        crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.x = plant_holdings(crm.pg, REP_A, "Gospodarstwo K04 X", NOW)
        self.y = plant_holdings(crm.pg, REP_A, "Gospodarstwo K04 Y", NOW)

    @property
    def both(self) -> list[str]:
        return [self.x.customer, self.y.customer]


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def refused_bodies(scene: Scene) -> dict[str, Any]:
    x = scene.x.customer
    return {
        "a malformed identifier": {"customer_ids": [x, MALFORMED_ID], "target": REP_B},
        "an empty list": {"customer_ids": [], "target": REP_B},
        "501 identifiers": {
            "customer_ids": [str(uuid.uuid4()) for _ in range(501)],
            "target": REP_B,
        },
        "an identifier named twice": {"customer_ids": [x, scene.y.customer, x], "target": REP_B},
        "an empty target": {"customer_ids": [x], "target": ""},
        "a malformed target": {"customer_ids": [x], "target": f"rep {MALFORMED_ID}"},
        "a target that is not text": {"customer_ids": [x], "target": 7},
    }


def test_k04_a_malformed_body_is_422_repeating_no_value(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    for name, body in refused_bodies(scene).items():
        response = reassign_raw(scene.manager, body)
        assert response.status_code == 422, (name, response.text[:300])
        assert MALFORMED_ID not in response.text, name
        assert scene.x.customer not in response.text, name
        assert '"input"' not in response.text, name
    assert snapshot(scene.crm.pg) == before


def refused_targets() -> dict[str, str]:
    return {
        "manager only": MANAGER,
        "administrator only": ADMINISTRATOR,
        "never seen": str(uuid.uuid4()),
        "rep never logged in": NEVER_LOGGED_IN,
    }


def test_k04_every_refused_target_gets_one_409(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    for name, target in refused_targets().items():
        for named in ([scene.x.customer], scene.both):
            response = reassign(scene.manager, named, target)
            assert status_and_json(response) == TARGET_REFUSED, (name, response.text[:300])
            assert target not in response.text
    assert snapshot(scene.crm.pg) == before


def test_k04_an_unknown_customer_is_answered_as_any_identifier_that_exists_nowhere(
    scene: Scene,
) -> None:
    before = snapshot(scene.crm.pg)
    single = reassign(scene.manager, [NOWHERE], REP_B)
    other = reassign(scene.manager, [NOWHERE_TOO], REP_B)
    bulk = reassign(scene.manager, [scene.x.customer, NOWHERE, scene.y.customer], REP_B)
    assert status_and_json(single) == NOT_FOUND
    assert answer(single) == answer(other) == answer(bulk)
    read = scene.manager.send("GET", f"/api/customers/{NOWHERE}")
    assert (single.status_code, single.content) == (read.status_code, read.content)
    assert snapshot(scene.crm.pg) == before


def test_k04_answer_order_target_before_customers_and_body_before_target(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    target_and_customer = reassign(scene.manager, [NOWHERE], MANAGER)
    assert status_and_json(target_and_customer) == TARGET_REFUSED
    body_and_target = reassign(scene.manager, [MALFORMED_ID], MANAGER)
    assert body_and_target.status_code == 422
    assert snapshot(scene.crm.pg) == before


def test_k04_contrast_the_same_requests_succeed_with_a_valid_target_and_customers(
    scene: Scene,
) -> None:
    moved(reassign(scene.manager, [scene.x.customer], REP_D))
    assert owners(scene.crm.pg, "customer")[scene.x.customer] == REP_D
    moved(reassign(scene.manager, scene.both, REP_B))
    after = owners(scene.crm.pg, "customer")
    assert (after[scene.x.customer], after[scene.y.customer]) == (REP_B, REP_B)


def test_k04_contrast_the_copys_rep_item_alone_decides_the_target(scene: Scene) -> None:
    scene.crm.pg.rows(
        "UPDATE staff_display_name SET is_rep = false WHERE subject = %s RETURNING subject",
        (REP_D,),
    )
    before = snapshot(scene.crm.pg)
    assert status_and_json(reassign(scene.manager, [scene.x.customer], REP_D)) == TARGET_REFUSED
    assert snapshot(scene.crm.pg) == before
    scene.crm.pg.rows(
        "UPDATE staff_display_name SET is_rep = true WHERE subject = %s RETURNING subject",
        (REP_D,),
    )
    moved(reassign(scene.manager, [scene.x.customer], REP_D))
    assert owners(scene.crm.pg, "customer")[scene.x.customer] == REP_D


def test_k04_edge_a_target_holding_rep_and_manager_is_accepted(scene: Scene) -> None:
    moved(reassign(scene.manager, [scene.x.customer], REP_AND_MANAGER))
    assert owners(scene.crm.pg, "customer")[scene.x.customer] == REP_AND_MANAGER


def test_k04_edge_a_list_already_the_targets_succeeds_and_changes_nothing(scene: Scene) -> None:
    before = snapshot(scene.crm.pg)
    moved(reassign(scene.manager, scene.both, REP_A))
    assert snapshot(scene.crm.pg) == before


@contextmanager
def planted_failure(pg: Postgres, table: str, timing: str, condition: str) -> Iterator[None]:
    """A trigger raising on `table` when `condition` holds, removed afterwards."""
    function = sql.SQL(
        "CREATE FUNCTION eko307_fail() RETURNS trigger LANGUAGE plpgsql AS $$ "
        "BEGIN IF {} THEN RAISE EXCEPTION 'planted failure'; END IF; RETURN NEW; END $$"
    ).format(sql.SQL(condition))
    trigger = sql.SQL(
        "CREATE TRIGGER eko307_fail {} ON {} FOR EACH ROW EXECUTE FUNCTION eko307_fail()"
    ).format(sql.SQL(timing), sql.Identifier(table))
    with pg.connect() as connection:
        connection.execute(function)
        connection.execute(trigger)
    try:
        yield
    finally:
        with pg.connect() as connection:
            connection.execute(
                sql.SQL("DROP TRIGGER IF EXISTS eko307_fail ON {}").format(sql.Identifier(table))
            )
            connection.execute("DROP FUNCTION IF EXISTS eko307_fail()")


@pytest.mark.parametrize(
    "where",
    ["the second customer's write", "the first visit write", "the first event-record insert"],
)
def test_k04_a_failure_part_way_changes_nothing_and_a_retry_applies_each_effect_once(
    scene: Scene, where: str
) -> None:
    pg = scene.crm.pg
    second = max(scene.both)
    plants = {
        "the second customer's write": ("customer", "BEFORE UPDATE", f"NEW.id = '{second}'"),
        "the first visit write": ("visit", "BEFORE UPDATE", "true"),
        "the first event-record insert": ("calendar_event", "BEFORE INSERT", "true"),
    }
    before = snapshot(pg)
    with planted_failure(pg, *plants[where]):
        refused: httpx.Response = reassign(scene.manager, scene.both, REP_B)
    assert refused.status_code >= 500, refused.text[:300]
    assert snapshot(pg) == before
    moved(reassign(scene.manager, scene.both, REP_B))
    after_retry = snapshot(pg)
    expected = scene.x.future | scene.y.future
    assert set(queued(pg)) == expected
    assert len(after_retry["calendar_event"]) - len(before["calendar_event"]) == len(expected)
    customers = owners(pg, "customer")
    assert (customers[scene.x.customer], customers[scene.y.customer]) == (REP_B, REP_B)
    moved(reassign(scene.manager, scene.both, REP_B))
    assert snapshot(pg) == after_retry
