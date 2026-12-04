"""EKO-4-05 K-01 (ACT-4; gate 1 G-2 A, G-5 A): the reminders answer holds exactly the caller's
actions that are To do or In progress with a due day of today or earlier, earliest due day first,
then the oldest creation instant, and a count equal to the number of those entries.

Every case is run by rep A on its own customer, so the scope of K-03 cannot be what removes an
entry. The application's clock is frozen at `2026-12-01T10:00:00Z` (2026-12-01 in Warsaw).
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, Crm
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    TO_DO,
    body,
    change,
    create,
    created_id,
    edit,
    ok,
    own_note,
)
from tests.runtime.eko405.conftest import answered, due_ids, reminders

pytestmark = pytest.mark.runtime

NOW = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
DESCRIPTION = "Oddzwonić w sprawie nawozu"


class Scene:
    """Rep A's customer and one note; each action is created through the API one minute after
    the previous one, so the creation instants are distinct and increasing."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_a = customer(self.rep_a, "Gospodarstwo K01 405")
        self.note_a = own_note(self.rep_a, self.customer_a)
        self.made = 0

    def make(
        self,
        due: str | None,
        status: str = TO_DO,
        description: str = DESCRIPTION,
        at: datetime | None = None,
    ) -> str:
        self.made += 1
        self.clock.at = at if at is not None else NOW - timedelta(days=1, minutes=-self.made)
        action_id = created_id(create(self.rep_a, body(self.note_a, description, due_date=due)))
        if status != TO_DO:
            assert ok(change(self.rep_a, action_id, status))["status"] == status
        self.clock.at = NOW
        return action_id

    def answer(self) -> httpx.Response:
        return reminders(self.rep_a)


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


class Matrix:
    """K-01's fixture (a) to (g), all on the same note and owned by rep A."""

    def __init__(self, scene: Scene) -> None:
        self.b = scene.make("2026-11-20", IN_PROGRESS)
        self.c = scene.make("2026-11-20", DONE)
        self.d = scene.make("2026-11-20", CANCELLED)
        self.a = scene.make("2026-12-01")
        self.e = scene.make("2026-12-02")
        self.f = scene.make(None)
        self.g = scene.make(None, IN_PROGRESS, at=NOW - timedelta(days=400))


@pytest.fixture
def matrix(scene: Scene) -> Matrix:
    return Matrix(scene)


def test_k01_the_answer_is_exactly_the_open_actions_due_today_or_earlier(
    scene: Scene, matrix: Matrix
) -> None:
    count, entries = answered(scene.answer())
    assert [entry["id"] for entry in entries] == [matrix.b, matrix.a]
    assert count == 2
    assert [(entry["status"], entry["due_date"]) for entry in entries] == [
        (IN_PROGRESS, "2026-11-20"),
        (TO_DO, "2026-12-01"),
    ]


Step = Callable[[Scene, Matrix], httpx.Response]
EDITED_UNDATED = {"description": DESCRIPTION, "due_date": None}
EDITED_TODAY = {"description": DESCRIPTION, "due_date": "2026-12-01"}
# One write each, from the matrix state; the expected answer in its order (G-5 A).
STEPS: dict[str, tuple[Step, Callable[[Matrix], list[str]]]] = {
    "a-done": (lambda s, m: change(s.rep_a, m.a, DONE), lambda m: [m.b]),
    "a-cancelled": (lambda s, m: change(s.rep_a, m.a, CANCELLED), lambda m: [m.b]),
    "a-due-date-removed": (lambda s, m: edit(s.rep_a, m.a, EDITED_UNDATED), lambda m: [m.b]),
    "d-cancelled-to-to-do": (lambda s, m: change(s.rep_a, m.d, TO_DO), lambda m: [m.b, m.d, m.a]),
    "e-due-today": (lambda s, m: edit(s.rep_a, m.e, EDITED_TODAY), lambda m: [m.b, m.a, m.e]),
}


@pytest.mark.parametrize("step", sorted(STEPS))
def test_k01_one_write_moves_an_action_in_or_out_at_once(
    scene: Scene, matrix: Matrix, step: str
) -> None:
    write, expected = STEPS[step]
    assert due_ids(scene.answer()) == [matrix.b, matrix.a]
    assert write(scene, matrix).status_code == 200
    assert due_ids(scene.answer()) == expected(matrix), step


def test_k01_order_is_earliest_due_day_then_oldest_creation(scene: Scene) -> None:
    # Created latest due day first, so neither the creation order alone nor the identifier order
    # gives the expected one; six on one day make a chance match of the identifier order 1 in 720.
    later = scene.make("2026-11-30")
    same_day = [scene.make("2026-11-25") for _ in range(6)]
    earliest = scene.make("2026-11-02")
    assert due_ids(scene.answer()) == [earliest, *same_day, later]


def test_k01_contrast_due_today_is_in_and_due_tomorrow_is_not(scene: Scene) -> None:
    today = scene.make("2026-12-01", description="Bliźniak terminu")
    tomorrow = scene.make("2026-12-02", description="Bliźniak terminu")
    ids = due_ids(scene.answer())
    assert ids == [today]
    assert tomorrow not in ids


def test_k01_no_due_date_never_appears_whatever_its_status_or_age(scene: Scene) -> None:
    undated = [
        scene.make(None, status, at=NOW - timedelta(days=age))
        for status in (TO_DO, IN_PROGRESS)
        for age in (0, 400, 4000)
    ]
    assert len(undated) == 6
    assert answered(scene.answer()) == (0, [])
    scene.clock.at = datetime(2099, 1, 1, tzinfo=UTC)
    assert answered(scene.answer()) == (0, [])


def test_k01_edge_nothing_due_is_a_success_with_count_zero(scene: Scene) -> None:
    response = scene.answer()
    assert response.status_code == 200
    assert answered(response) == (0, [])


def test_k01_edge_one_due_action_gives_count_one(scene: Scene) -> None:
    only = scene.make("2026-11-30")
    count, entries = answered(scene.answer())
    assert (count, [entry["id"] for entry in entries]) == (1, [only])


def test_k01_edge_101_due_actions_all_appear_with_no_cap(scene: Scene) -> None:
    made = {scene.make("2026-11-30") for _ in range(101)}
    count, entries = answered(scene.answer())
    assert count == 101
    assert {entry["id"] for entry in entries} == made


def test_k01_edge_twins_from_one_note_are_two_entries(scene: Scene) -> None:
    first = scene.make("2026-11-30", description="Ten sam opis")
    second = scene.make("2026-11-30", description="Ten sam opis")
    assert due_ids(scene.answer()) == [first, second]


def test_k01_edge_an_action_the_manager_created_for_the_rep_is_in_its_answer(
    scene: Scene,
) -> None:
    manager = scene.crm.login(MANAGER, ["manager"])
    manager_note = own_note(manager, scene.customer_a, "Notatka kierownika")
    for_a = created_id(create(manager, body(manager_note, due_date="2026-11-30")))
    assert due_ids(scene.answer()) == [for_a]
