"""EKO-4-05 K-04 (ACC-6; ADR-0005-C25, C26; the draft addendum's ADR-0005 text): each reminders
entry is the same action answer EKO-4-04 serves: for the same caller at the same instant it equals
the by-identifier read, field for field, so it carries no staff subject, and names, flags, Overdue
and the manager mark exactly as EKO-4-04 pins them.

Run on K-03's fixture, where A1 is due today (not Overdue) and every other action due yesterday.
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko404.conftest import SORTED_ACTION_KEYS, ok, read
from tests.runtime.eko405.conftest import (
    NAMES,
    SUBJECTS,
    World,
    answered,
    name_forms,
    reminders,
)

pytestmark = pytest.mark.runtime


def test_k04_every_entry_equals_the_by_identifier_read_for_the_same_caller(world: World) -> None:
    compared = 0
    for name, browser in world.callers.items():
        _, entries = answered(reminders(browser))
        for entry in entries:
            assert sorted(entry) == SORTED_ACTION_KEYS, name
            assert entry == ok(read(browser, entry["id"])), (name, entry["id"])
            compared += 1
    assert compared == sum(len(ids) for ids in world.expected.values())


def test_k04_due_today_is_not_overdue_and_yesterday_is(world: World) -> None:
    _, entries = answered(reminders(world.rep_a))
    overdue = {entry["id"]: entry["overdue"] for entry in entries}
    assert overdue == {world.a1: False, world.m1: True}


def test_k04_no_answer_carries_a_staff_subject(world: World) -> None:
    stored = {
        subject
        for row in world.crm.pg.rows("SELECT owner_subject, author_subject FROM action")
        for subject in row
    }
    # Contrast: every marker subject is in the action rows the answers are made from.
    assert set(SUBJECTS) <= stored
    for name, browser in world.callers.items():
        response = reminders(browser)
        assert response.status_code == 200
        for subject in SUBJECTS:
            assert subject not in response.text, (name, subject)
            assert subject not in str(response.headers.multi_items()), (name, subject)


def test_k04_names_reach_only_a_caller_whose_answer_holds_the_action(world: World) -> None:
    a_answer = reminders(world.rep_a).text
    b_answer = reminders(world.rep_b).text
    for marker in name_forms(REP_A):
        assert marker not in b_answer, marker
    # Contrast: A's own answer names A, in the form the copy holds.
    _, entries = answered(reminders(world.rep_a))
    names = {entry["id"]: (entry["owner_name"], entry["author_name"]) for entry in entries}
    assert names[world.a1] == (NAMES[REP_A], NAMES[REP_A])
    assert names[world.m1] == (NAMES[REP_A], NAMES[MANAGER])
    assert any(marker in a_answer for marker in name_forms(REP_A))
    assert all(marker not in b_answer for marker in name_forms(MANAGER))
    assert NAMES[REP_B] in b_answer


def test_k04_m1_keeps_its_manager_mark_and_a1_has_none(world: World) -> None:
    _, entries = answered(reminders(world.rep_a))
    marks = {entry["id"]: entry["by_manager"] for entry in entries}
    assert marks == {world.a1: False, world.m1: True}
    flags = {e["id"]: (e["owned_by_caller"], e["authored_by_caller"]) for e in entries}
    assert flags == {world.a1: (True, True), world.m1: (True, False)}
    _, of_manager = answered(reminders(world.manager))
    shown = [
        (e["id"], e["by_manager"], e["owned_by_caller"], e["authored_by_caller"])
        for e in of_manager
    ]
    assert shown == [(world.m1, True, False, True)]
