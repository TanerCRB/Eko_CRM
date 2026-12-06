"""EKO-3-13 K-03 and the K-03 half of K-07 (ADR-0003-C51 as cited by C52; ADR-0003-C54: the
customer lock is the write's first lock): a status change or an edit of an open action, started
while a reassignment of its customer holds the customer row and has not yet reached its action
statement, waits on the customer row and never on the action row, so neither side deadlocks.

The reassignment is held after locking the customer and before its action statement, on its
first visit update (`BEFORE_ACTIONS`). A write that locked the action row first would hold it
while waiting for the customer, and the reassignment's action statement would then wait for the
write: PostgreSQL aborts one of them (SQLSTATE 40P01), which shows here as an error answer.
Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko307.conftest import NOWHERE, answer, moved, owners, without_owner
from tests.runtime.eko313.conftest import (
    BEFORE_ACTIONS,
    EDIT,
    Scene,
    nothing_sent_but_the_moves,
    open_owned_by,
    race,
    unblocked,
)
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
)
from tests.runtime.eko404.conftest import IN_PROGRESS, change, change_rows, edit, ok

pytestmark = pytest.mark.runtime


def writes(scene: Scene) -> dict[str, Callable[[str], httpx.Response]]:
    return {
        "status change": lambda action: change(scene.rep_a, action, IN_PROGRESS),
        "edit": lambda action: edit(scene.rep_a, action, EDIT),
    }


@pytest.mark.parametrize("kind", ["status change", "edit"])
def test_k03_a_write_held_by_a_reassignment_before_its_action_statement_does_not_deadlock(
    outbound: Outbound, scene: Scene, kind: str
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    write = writes(scene)[kind]
    row_before = without_owner(scene.pg, "action")[scene.o]
    history = change_rows(scene.pg, scene.o)
    raced = race(scene, BEFORE_ACTIONS, [scene.x], lambda: write(scene.o))
    assert raced.reassigned.status_code < 500 and raced.written.status_code < 500, (
        raced.reassigned.status_code,
        raced.written.status_code,
    )
    moved(raced.reassigned)
    assert answer(raced.written) == answer(write(NOWHERE)), raced.written.text[:300]
    assert raced.written.status_code == 404
    assert owners(scene.pg, "action")[scene.o] == REP_B
    assert without_owner(scene.pg, "action")[scene.o] == row_before
    assert change_rows(scene.pg, scene.o) == history
    assert open_owned_by(scene.pg, scene.x, REP_A) == []
    assert raced.lock_wait_seen, "the write answered without waiting for the reassignment"
    nothing_sent_but_the_moves(scene, outbound, {scene.fx})


def test_k03_contrast_a_reassignment_of_another_customer_does_not_hold_the_status_change(
    scene: Scene,
) -> None:
    reassigned, written = unblocked(
        scene, BEFORE_ACTIONS, [scene.y], lambda: change(scene.rep_a, scene.o, IN_PROGRESS)
    )
    moved(reassigned)
    assert ok(written)["status"] == IN_PROGRESS
    assert owners(scene.pg, "action")[scene.o] == REP_A
