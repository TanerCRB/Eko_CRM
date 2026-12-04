"""EKO-4-05 K-03 (ACC-4, ACC-5, ACC-8, PRH-4; gate 1 G-1 A; the draft addendum's ADR-0003-C50):
a caller's reminders hold only the actions it owns or authored, inside EKO-4-04's action read
scope (the customer's owner, by join), and only a caller holding `rep` or `manager` gets an
answer.

Before reassignment the scope and the owner-or-author selection coincide for every action an
operation can make, so P (owner and author A) is planted on rep B's customer: it is the only row
that tells the two apart, and it is in nobody's answer. Runtime, on real PostgreSQL and the OIDC
stub; every value is synthetic.
"""

import pytest
from psycopg import sql

from tests.runtime.eko301.conftest import MANAGER, REP_A
from tests.runtime.eko401.conftest import answer, status_and_json
from tests.runtime.eko404.conftest import plant_action
from tests.runtime.eko405.conftest import (
    PAST,
    World,
    due_ids,
    reminders,
)

pytestmark = pytest.mark.runtime


@pytest.mark.parametrize("caller", ["rep_a", "rep_b", "manager", "both"])
def test_k03_each_caller_gets_exactly_what_it_owns_or_authored_in_its_scope(
    world: World, caller: str
) -> None:
    found = due_ids(reminders(world.callers[caller]))
    assert len(found) == len(set(found))
    assert set(found) == world.expected[caller], caller
    assert world.planted not in found


def test_k03_the_planted_action_is_in_nobodys_answer(world: World) -> None:
    for name, browser in world.callers.items():
        assert world.planted not in due_ids(reminders(browser)), name


@pytest.mark.parametrize("refused", ["administrator-only", "role-less", "no-session"])
def test_k03_only_rep_or_manager_gets_an_answer(world: World, refused: str) -> None:
    browser, expected = world.refused[refused]
    assert status_and_json(reminders(browser)) == expected


def test_k03_reps_answer_is_the_same_in_a_world_without_rep_b(world: World) -> None:
    before = answer(reminders(world.rep_a))
    assert set(due_ids(reminders(world.rep_a))) == world.expected["rep_a"]
    with world.crm.pg.connect() as connection:
        doomed = sql.Literal(world.customer_b)
        for statement in (
            "DELETE FROM action_status_change WHERE action_id IN "
            "(SELECT id FROM action WHERE customer_id = {})",
            "DELETE FROM action WHERE customer_id = {}",
            "DELETE FROM note WHERE customer_id = {}",
            "DELETE FROM customer_contact WHERE customer_id = {}",
            "DELETE FROM customer WHERE id = {}",
        ):
            connection.execute(sql.SQL(statement).format(doomed))
    assert world.crm.pg.rows("SELECT 1 FROM action WHERE id = %s", (world.b1,)) == []
    assert answer(reminders(world.rep_a)) == before


def test_k03_contrast_the_planted_action_moved_to_as_customer_is_in_as_answer(
    world: World,
) -> None:
    assert world.planted not in due_ids(reminders(world.rep_a))
    world.crm.pg.rows(
        "UPDATE action SET customer_id = %s WHERE id = %s RETURNING id",
        (world.customer_a, world.planted),
    )
    assert world.planted in due_ids(reminders(world.rep_a))


def test_k03_contrast_m1_authored_by_a_is_not_in_the_managers_answer(world: World) -> None:
    # M1 as it stands, but with author A instead of the manager: one element changes.
    twin = plant_action(world.crm.pg, world.manager_note, REP_A, REP_A, due_date=PAST)
    assert world.m1 in due_ids(reminders(world.manager))
    assert twin not in due_ids(reminders(world.manager))
    assert twin in due_ids(reminders(world.rep_a))
    stored = world.crm.pg.rows(
        "SELECT author_subject FROM action WHERE id IN (%s, %s) ORDER BY author_subject",
        (world.m1, twin),
    )
    assert sorted(row[0] for row in stored) == sorted([MANAGER, REP_A])


def test_k03_edge_an_open_action_on_an_archived_own_customer_still_appears(world: World) -> None:
    # Archived by SQL, so no archive side effect on the actions (EKO-4-06) can reach this case.
    world.crm.pg.rows(
        "UPDATE customer SET archived_at = '2026-11-30T12:00:00Z' WHERE id = %s RETURNING id",
        (world.customer_a,),
    )
    archived = world.crm.pg.rows(
        "SELECT archived_at IS NOT NULL FROM customer WHERE id = %s", (world.customer_a,)
    )
    assert archived == [(True,)]
    assert set(due_ids(reminders(world.rep_a))) == world.expected["rep_a"]
