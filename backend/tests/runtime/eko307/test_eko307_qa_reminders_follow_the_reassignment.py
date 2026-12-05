"""EKO-3-07 K-02 with EKO-4-05 K-03, QA (G-2 A; ADR-0003-C47, C50, C52): after a reassignment
the customer's open actions are in the new owner's reminders and in nobody else's, and a Done one
is in nobody's.

Rep A owns customer X with A's note n; from n, A's To do action due on the instant's Warsaw day,
A's In progress action due the day before, and A's Done action due on that day, every one owned
and authored by A. The manager then moves X to rep B. Two mechanisms decide the answers, one per
assertion: B gets the open actions only because the reassignment made B their owner (B neither
authored them nor would own them otherwise), and A loses them only because the customer scope
filters the reminders (A still authored them, so the owned-or-authored selection alone keeps
them). The contrast is the same scene without the reassignment. Runtime, on real PostgreSQL and
the OIDC stub; every value is synthetic.
"""

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import NOW, moved, plant_customer, reassign
from tests.runtime.eko403.conftest import plant_note
from tests.runtime.eko404.conftest import DONE, IN_PROGRESS, TO_DO, plant_action
from tests.runtime.eko405.conftest import due_ids, reminders

pytestmark = pytest.mark.runtime

# The Warsaw day of the injected instant (2026-11-12 08:00 UTC), and the day before it.
TODAY, YESTERDAY = "2026-11-12", "2026-11-11"


class Scene:
    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        pg = crm.pg
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.manager: Browser = crm.login(MANAGER, ["manager"])
        self.x = plant_customer(pg, REP_A, "Gospodarstwo QA przypomnienia X")
        note = plant_note(pg, REP_A, self.x, "Notatka QA przypomnienia")
        self.to_do = plant_action(pg, note, REP_A, REP_A, status=TO_DO, due_date=TODAY)
        self.in_progress = plant_action(
            pg, note, REP_A, REP_A, status=IN_PROGRESS, due_date=YESTERDAY
        )
        self.done = plant_action(pg, note, REP_A, REP_A, status=DONE, due_date=TODAY)

    @property
    def open(self) -> set[str]:
        return {self.to_do, self.in_progress}

    def answers(self) -> dict[str, list[str]]:
        return {
            "rep_a": due_ids(reminders(self.rep_a)),
            "rep_b": due_ids(reminders(self.rep_b)),
            "manager": due_ids(reminders(self.manager)),
        }


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


def test_qa_after_the_reassignment_the_open_actions_are_the_new_owners_reminders(
    scene: Scene,
) -> None:
    moved(reassign(scene.manager, [scene.x], REP_B))
    found = scene.answers()
    assert set(found["rep_b"]) == scene.open, found
    assert set(found["rep_a"]) == set(), found
    assert set(found["manager"]) == set(), found
    for name, ids in found.items():
        assert scene.done not in ids, name


def test_qa_contrast_without_the_reassignment_they_are_the_previous_owners(
    scene: Scene,
) -> None:
    found = scene.answers()
    assert set(found["rep_a"]) == scene.open, found
    assert set(found["rep_b"]) == set(), found
    assert set(found["manager"]) == set(), found
    for name, ids in found.items():
        assert scene.done not in ids, name
