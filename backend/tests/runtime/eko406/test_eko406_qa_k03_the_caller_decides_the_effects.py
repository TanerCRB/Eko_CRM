"""EKO-4-06 K-03, added by QA: the caller contrast of K-03 (iii) with both halves asserting the
effects themselves.

The developer pair compares rep B's refused request (nothing changes) with rep A's identical one,
whose half only asserts that something changed. The archived state alone satisfies that, so an
archive that cancels nothing passes it (M-EKO-4-06-37). Here the one element that changes is the
caller, and each half names the rows it must change: rep A's request writes X's archived state,
its future visit, its To do and In progress actions and one history row for each of the two; rep
B's identical request writes nothing. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

import json

import pytest

from tests.runtime.eko301.conftest import Crm
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko406.conftest import changed_rows, owned_rows, stored_flags
from tests.runtime.eko406.test_eko406_k03_archive_touches_no_other_customer import NOTHING, Scene

pytestmark = pytest.mark.runtime


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_qa_k03_contrast_the_owning_reps_request_cancels_xs_open_records(scene: Scene) -> None:
    pg = scene.crm.pg
    before = owned_rows(pg)
    assert archive(scene.rep_a, scene.x.customer).status_code == 200
    changed = changed_rows(before, owned_rows(pg))
    added = changed["action_status_change"]
    after = owned_rows(pg)["action_status_change"]
    assert changed["customer"] == {scene.x.customer}
    assert changed["visit"] == {scene.x.future}
    assert stored_flags(pg, scene.x.future) == (False, True)
    assert changed["action"] == {scene.x.to_do, scene.x.in_progress}
    assert sorted(json.loads(after[row])["action_id"] for row in added) == sorted(
        [scene.x.to_do, scene.x.in_progress]
    )


def test_qa_k03_contrast_another_reps_identical_request_changes_nothing(scene: Scene) -> None:
    before = owned_rows(scene.crm.pg)
    assert archive(scene.rep_b, scene.x.customer).status_code == 404
    assert changed_rows(before, owned_rows(scene.crm.pg)) == NOTHING
    assert stored_flags(scene.crm.pg, scene.x.future) == (False, False)
