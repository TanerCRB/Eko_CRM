"""EKO-5-04 K-07 (VIS-11, VIS-12; the EKO-5-04 addendum): a decision changes nothing but its own
visit and its own event records and jobs. A note the owner adds to V while it is Awaiting
decision is accepted and survives both choices; a twin visit of the same customer at the same
time, also Awaiting decision, another rep's Awaiting-decision visit, every customer, note and
action row stay byte-equal; the double receives nothing but the reschedule's one create of V.
Contrast: V itself changes in the same run, and the twin changes only once decided itself.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko403.conftest import (
    add_to_visit,
    added_id,
    customer_notes,
    listed,
    visit_notes,
)
from tests.runtime.eko404.conftest import body, create, created_id
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror, make_customer
from tests.runtime.eko504.conftest import (
    decide_cancel,
    decide_reschedule,
    deleted_in_google,
    drain,
    job_rows_except,
    linked,
    owned_rows,
    record_rows_except,
    visit_row,
    visit_rows_except,
)

pytestmark = pytest.mark.runtime

GRANT_A = "rt-k07-504-a"
GRANT_B = "rt-k07-504-b"
NOTE_TEXT = "Notatka przy decyzji 504"
DECISIONS: dict[str, Callable[[Browser, str], httpx.Response]] = {
    "reschedule": lambda browser, visit_id: decide_reschedule(browser, visit_id),
    "cancel": lambda browser, visit_id: decide_cancel(browser, visit_id),
}


class Scene:
    """Rep A's customer C with V and its twin T (same start and end), both Awaiting decision, a
    note of A's on V with an action from it; rep B's visit X, Awaiting decision too."""

    def __init__(self, mirror: Mirror) -> None:
        self.mirror = mirror
        self.rep_a = linked(mirror, REP_A, ["rep"], GRANT_A)
        self.rep_b = linked(mirror, REP_B, ["rep"], GRANT_B)
        self.customer = make_customer(self.rep_a)
        self.v, _ = deleted_in_google(mirror, self.rep_a, GRANT_A, self.customer)
        self.t, _ = deleted_in_google(mirror, self.rep_a, GRANT_A, self.customer)
        self.x, _ = deleted_in_google(mirror, self.rep_b, GRANT_B)
        added = add_to_visit(self.rep_a, self.v, {"text": NOTE_TEXT})
        assert added.status_code == 201, added.text[:300]
        self.note = added_id(added)
        self.action = created_id(create(self.rep_a, body(self.note, "Akcja przy decyzji 504")))


@pytest.fixture
def scene(mirror: Mirror) -> Scene:
    return Scene(mirror)


def note_listed(browser: Browser, response: httpx.Response, note_id: str) -> dict[str, str]:
    assert response.status_code == 200, response.text[:300]
    [found] = [note for note in listed(response) if note["id"] == note_id]
    return found


@pytest.mark.parametrize("decision", sorted(DECISIONS))
def test_eko504_k07_a_decision_changes_only_its_own_visit_records_and_jobs(
    scene: Scene, decision: str
) -> None:
    pg = scene.mirror.pg
    on_visit = note_listed(scene.rep_a, visit_notes(scene.rep_a, scene.v), scene.note)
    on_customer = note_listed(scene.rep_a, customer_notes(scene.rep_a, scene.customer), scene.note)
    v_before = visit_row(pg, scene.v)
    others = visit_rows_except(pg, scene.v)
    records = record_rows_except(pg, scene.v)
    jobs = job_rows_except(pg, scene.v)
    owned = owned_rows(pg)
    scene.mirror.calendar.forget()

    response = DECISIONS[decision](scene.rep_a, scene.v)
    drain(scene.mirror)

    assert response.status_code == 200, response.text[:300]
    assert visit_row(pg, scene.v) != v_before
    assert visit_rows_except(pg, scene.v) == others
    assert record_rows_except(pg, scene.v) == records
    assert job_rows_except(pg, scene.v) == jobs
    assert owned_rows(pg) == owned
    assert note_listed(scene.rep_a, visit_notes(scene.rep_a, scene.v), scene.note) == on_visit
    assert (
        note_listed(scene.rep_a, customer_notes(scene.rep_a, scene.customer), scene.note)
        == on_customer
    )
    writes = scene.mirror.calendar.writes()
    if decision == "reschedule":
        [insert] = writes
        assert insert.operation == "insert"
        assert f"{ENVIRONMENT}:{scene.v}" in insert.body["extendedProperties"]["private"].values()
    else:
        assert writes == []

    # Contrast: the twin changes only once it is decided itself.
    twin_before = visit_row(pg, scene.t)
    assert decide_cancel(scene.rep_a, scene.t).status_code == 200
    assert visit_row(pg, scene.t) != twin_before


@pytest.mark.parametrize("decision", sorted(DECISIONS))
def test_eko504_k07_a_note_added_after_the_decision_is_still_accepted(
    scene: Scene, decision: str
) -> None:
    assert DECISIONS[decision](scene.rep_a, scene.v).status_code == 200

    later = add_to_visit(scene.rep_a, scene.v, {"text": "Notatka po decyzji 504"})

    assert later.status_code == 201, later.text[:300]
