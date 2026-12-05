"""EKO-4-06 K-03 (CUS-9, PRH-5, ACC-4, ACC-8, PRH-4; the EKO-4-06 addendum's ADR-0003-C51):
archiving one customer changes no other customer's visit, note or action, the same rep's other
customer included; a rep archiving another rep's customer is answered as an identifier that exists
nowhere and changes nothing anywhere.

Rep A holds X and W, W named as X; rep B holds V. Each holds a future visit, a Held visit, a To do
action, an In progress action and a note. Every row of every owned table is compared before and
after each archive. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    ROLE_LESS,
    Crm,
)
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko401.conftest import NOT_FOUND, answer, customer, status_and_json
from tests.runtime.eko404.conftest import (
    IN_PROGRESS,
    body,
    change,
    create,
    created_id,
    ok,
    own_note,
)
from tests.runtime.eko406.conftest import changed_rows, nowhere, owned_rows, plant_visit

pytestmark = pytest.mark.runtime

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
NAME = "Gospodarstwo Bliźniacze K03"
NOT_PERMITTED = (403, {"detail": "not permitted"})


class Records:
    """One customer's records of K-03."""

    def __init__(self, crm: Crm, browser: Browser, owner: str, name: str) -> None:
        self.customer = customer(browser, name)
        self.future = plant_visit(crm.pg, owner, self.customer, NOW + HOUR, NOW + 2 * HOUR)
        self.held = plant_visit(crm.pg, owner, self.customer, NOW - 3 * HOUR, NOW - 2 * HOUR)
        self.note = own_note(browser, self.customer, f"Notatka {name}")
        self.to_do = created_id(create(browser, body(self.note, "Akcja do zrobienia")))
        self.in_progress = created_id(create(browser, body(self.note, "Akcja w toku")))
        ok(change(browser, self.in_progress, IN_PROGRESS))


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(NOW)
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b: Browser = crm.login(REP_B, ["rep"])
        self.x = Records(crm, self.rep_a, REP_A, NAME)
        self.w = Records(crm, self.rep_a, REP_A, NAME)
        self.v = Records(crm, self.rep_b, REP_B, "Gospodarstwo B K03")

    def expected_effects(self, before: dict[str, dict[str, str]]) -> dict[str, set[str]]:
        """X's archived state, its future visit and two open actions, and two new history rows
        of those actions: K-01's and K-02's effects, nothing else."""
        after = owned_rows(self.crm.pg)
        added = set(after["action_status_change"]) - set(before["action_status_change"])
        assert {json.loads(after["action_status_change"][row])["action_id"] for row in added} == {
            self.x.to_do,
            self.x.in_progress,
        }
        return {
            "customer": {self.x.customer},
            "customer_contact": set(),
            "visit": {self.x.future},
            "note": set(),
            "action": {self.x.to_do, self.x.in_progress},
            "action_status_change": added,
            "visit_calendar_transfer": set(),
        }


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


NOTHING: dict[str, set[str]] = {
    table: set()
    for table in (
        "customer",
        "customer_contact",
        "visit",
        "note",
        "action",
        "action_status_change",
        "visit_calendar_transfer",
    )
}

ARCHIVERS = [
    pytest.param(REP_A, ["rep"], id="owning-rep"),
    pytest.param(MANAGER, ["manager"], id="manager-only"),
    pytest.param(REP_AND_MANAGER, ["rep", "manager"], id="rep-and-manager"),
]


@pytest.mark.parametrize(("subject", "roles"), ARCHIVERS)
def test_k03_an_archive_of_x_changes_only_xs_own_records(
    scene: Scene, subject: str, roles: list[str]
) -> None:
    archiver = scene.rep_a if subject == REP_A else scene.crm.login(subject, roles)
    before = owned_rows(scene.crm.pg)
    assert archive(archiver, scene.x.customer).status_code == 200
    assert changed_rows(before, owned_rows(scene.crm.pg)) == scene.expected_effects(before)


def test_k03_contrast_xs_records_change_while_the_same_reps_twin_w_stays(scene: Scene) -> None:
    before = owned_rows(scene.crm.pg)
    assert archive(scene.rep_a, scene.x.customer).status_code == 200
    changed = changed_rows(before, owned_rows(scene.crm.pg))
    assert {scene.x.future, scene.x.to_do} <= changed["visit"] | changed["action"]
    assert not {scene.w.future, scene.w.to_do, scene.w.in_progress} & (
        changed["visit"] | changed["action"]
    )


def test_k03_another_reps_archive_of_x_is_answered_as_nowhere_and_changes_nothing(
    scene: Scene,
) -> None:
    before = owned_rows(scene.crm.pg)
    refused = archive(scene.rep_b, scene.x.customer)
    missing = archive(scene.rep_b, nowhere())
    assert status_and_json(refused) == NOT_FOUND
    assert answer(refused) == answer(missing)
    assert changed_rows(before, owned_rows(scene.crm.pg)) == NOTHING


def test_k03_contrast_the_same_request_by_the_owning_rep_has_effects(scene: Scene) -> None:
    before = owned_rows(scene.crm.pg)
    assert archive(scene.rep_a, scene.x.customer).status_code == 200
    assert changed_rows(before, owned_rows(scene.crm.pg)) != NOTHING


@pytest.mark.parametrize(
    ("subject", "roles"),
    [
        pytest.param(ADMINISTRATOR, ["administrator"], id="administrator-only"),
        pytest.param(ROLE_LESS, [], id="role-less"),
    ],
)
def test_k03_a_caller_without_crm_roles_gets_403_and_nothing_changes(
    scene: Scene, subject: str, roles: list[str]
) -> None:
    caller = scene.crm.login(subject, roles)
    before = owned_rows(scene.crm.pg)
    assert status_and_json(archive(caller, scene.x.customer)) == NOT_PERMITTED
    assert changed_rows(before, owned_rows(scene.crm.pg)) == NOTHING


def test_k03_edge_no_session_gets_401_and_nothing_changes(scene: Scene) -> None:
    anonymous = scene.crm.open_browser(scene.crm.app)
    before = owned_rows(scene.crm.pg)
    assert archive(anonymous, scene.x.customer).status_code == 401
    assert changed_rows(before, owned_rows(scene.crm.pg)) == NOTHING
