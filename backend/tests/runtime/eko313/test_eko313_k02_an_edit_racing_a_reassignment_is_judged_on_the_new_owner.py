"""EKO-3-13 K-02 and the K-02 half of K-07 (ADR-0003-C54 with C49, C-1 A): an owner's edit of a
Done or Cancelled action, racing a reassignment of its customer away from it, waits for it and is
judged on the committed customer row: answered as an action that exists nowhere, with the
description and due date left as they were.

The reassignment is held after its writes (`AFTER_WRITES`). Runtime, on real PostgreSQL and the
OIDC stub; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko307.conftest import NOWHERE, answer, moved, owners
from tests.runtime.eko313.conftest import (
    AFTER_WRITES,
    EDIT,
    Scene,
    nothing_sent_but_the_moves,
    open_owned_by,
    race,
    recorded,
    unblocked,
)
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
)
from tests.runtime.eko404.conftest import CANCELLED, DONE, edit, ok, raw_action

pytestmark = pytest.mark.runtime


@pytest.mark.parametrize("status", [DONE, CANCELLED])
def test_k02_an_edit_racing_a_reassignment_is_answered_missing_and_writes_nothing(
    outbound: Outbound, scene: Scene, status: str
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    action = scene.actions[status]
    before = recorded(scene.pg, action)
    raced = race(scene, AFTER_WRITES, [scene.x], lambda: edit(scene.rep_a, action, EDIT))
    moved(raced.reassigned)
    assert answer(raced.written) == answer(edit(scene.rep_a, NOWHERE, EDIT)), raced.written.text
    assert raced.written.status_code == 404
    assert recorded(scene.pg, action) == before
    assert owners(scene.pg, "customer")[scene.x] == REP_B
    assert open_owned_by(scene.pg, scene.x, REP_A) == []
    assert raced.lock_wait_seen, "the edit answered without waiting for the reassignment"
    nothing_sent_but_the_moves(scene, outbound, {scene.fx})


@pytest.mark.parametrize("status", [DONE, CANCELLED])
def test_k02_contrast_a_reassignment_of_another_customer_does_not_hold_the_edit(
    scene: Scene, status: str
) -> None:
    action = scene.actions[status]
    reassigned, written = unblocked(
        scene, AFTER_WRITES, [scene.y], lambda: edit(scene.rep_a, action, EDIT)
    )
    moved(reassigned)
    shown = ok(written)
    assert (shown["description"], shown["due_date"]) == (EDIT["description"], EDIT["due_date"])
    assert EDIT["description"] in raw_action(scene.pg, action)
