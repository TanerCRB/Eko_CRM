"""EKO-3-13 K-01 and the K-01 half of K-07 (ADR-0003-C54, with C52, C47, C48): a reopen by a
caller holding `rep` without `manager`, racing a reassignment of the action's customer, waits for
it and is judged on the committed customer row. It is answered as an action that exists nowhere,
nothing is written, and no open action on the customer is left with the previous owner.

The reassignment is held after its writes (`AFTER_WRITES`), the reopen started against it, the
reassignment released once the reopen waits on a row lock. Runtime, on real PostgreSQL and the
OIDC stub; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko307.conftest import NOWHERE, answer, moved, owners, reassign
from tests.runtime.eko313.conftest import (
    AFTER_WRITES,
    REOPEN_IDS,
    REOPENS,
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
from tests.runtime.eko404.conftest import (
    ACCEPTED,
    TO_DO,
    TRANSITION_REFUSED,
    change,
    change_rows,
    ok,
)

pytestmark = pytest.mark.runtime


@pytest.mark.parametrize(("source", "target"), REOPENS, ids=REOPEN_IDS)
def test_k01_a_reopen_racing_a_reassignment_is_answered_missing_and_writes_nothing(
    outbound: Outbound, scene: Scene, source: str, target: str
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    action = scene.actions[source]
    before = recorded(scene.pg, action)
    raced = race(scene, AFTER_WRITES, [scene.x], lambda: change(scene.rep_a, action, target))
    moved(raced.reassigned)
    nowhere = change(scene.rep_a, NOWHERE, target)
    assert answer(raced.written) == answer(nowhere), raced.written.text[:300]
    assert raced.written.status_code == 404
    assert recorded(scene.pg, action) == before
    assert owners(scene.pg, "customer")[scene.x] == REP_B
    assert open_owned_by(scene.pg, scene.x, REP_A) == []
    assert raced.lock_wait_seen, "the reopen answered without waiting for the reassignment"
    nothing_sent_but_the_moves(scene, outbound, {scene.fx})


def test_k01_a_reopen_racing_a_bulk_reassignment_of_two_customers_is_answered_missing(
    scene: Scene,
) -> None:
    before = recorded(scene.pg, scene.d)
    raced = race(
        scene, AFTER_WRITES, [scene.x, scene.y], lambda: change(scene.rep_a, scene.d, TO_DO)
    )
    moved(raced.reassigned)
    assert answer(raced.written) == answer(change(scene.rep_a, NOWHERE, TO_DO))
    assert recorded(scene.pg, scene.d) == before
    assert open_owned_by(scene.pg, scene.x, REP_A) == []
    assert open_owned_by(scene.pg, scene.y, REP_A) == []
    assert {owners(scene.pg, "customer")[c] for c in (scene.x, scene.y)} == {REP_B}


@pytest.mark.parametrize(("source", "target"), REOPENS, ids=REOPEN_IDS)
def test_k01_contrast_a_reassignment_of_another_customer_does_not_hold_the_reopen(
    scene: Scene, source: str, target: str
) -> None:
    """The held reassignment names Y instead of X: the reopen on X is answered while Y is still
    held, as without any reassignment: the guard is per customer, not global."""
    action = scene.actions[source]
    history = change_rows(scene.pg, action)
    reassigned, written = unblocked(
        scene, AFTER_WRITES, [scene.y], lambda: change(scene.rep_a, action, target)
    )
    moved(reassigned)
    if (source, target) in ACCEPTED:
        assert ok(written)["status"] == target
        added = [row for row in change_rows(scene.pg, action) if row not in history]
        assert len(added) == 1 and REP_A in added[0]
        assert owners(scene.pg, "action")[action] == REP_A
    else:
        assert (written.status_code, written.json()) == TRANSITION_REFUSED
        assert change_rows(scene.pg, action) == history


def test_k01_edge_a_reopen_committed_before_the_reassignment_moves_with_it(scene: Scene) -> None:
    assert ok(change(scene.rep_a, scene.d, TO_DO))["status"] == TO_DO
    assert owners(scene.pg, "action")[scene.d] == REP_A
    moved(reassign(scene.manager, [scene.x], REP_B))
    assert owners(scene.pg, "action")[scene.d] == REP_B
    assert open_owned_by(scene.pg, scene.x, REP_A) == []
