"""EKO-3-13, QA (ADR-0003-C54: a status change and an edit take `FOR KEY SHARE` on the action's
customer row): the strength of that lock is observable. `FOR KEY SHARE` conflicts with the
reassignment's `FOR UPDATE` only (K-01..K-03), not with the `FOR NO KEY UPDATE` an archive's
`UPDATE` of the customer's `archived_at` takes. Taken as `FOR SHARE` or `FOR UPDATE` (QA mutations
M-EKO-3-13-09a..09d, which every other EKO-3-13 test let through), a rep's status change or edit
of an action of its customer X would wait for an archive of X in flight.

The archive, by the manager, is held after it has archived X and before its visit statement, on
the same `BEFORE UPDATE` trigger on `visit` as K-03 (`BEFORE_ACTIONS`). The write is answered while
the archive is still held, without a row-lock wait. Once released, the archive cancels a reopened
action as any other open one (EKO-4-06), so no open action is left on the archived customer. The
contrast, one element changed: the same reopen while a reassignment of X is held at the same point
waits and is answered as missing. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from tests.runtime.eko301.conftest import REP_A, REP_B
from tests.runtime.eko307.conftest import NOWHERE, answer, moved, owners, reassign
from tests.runtime.eko313.conftest import (
    BEFORE_ACTIONS,
    EDIT,
    WAIT_SECONDS,
    Scene,
    held,
    paused,
    row_lock_wait_or_answer,
)
from tests.runtime.eko404.conftest import CANCELLED, DONE, TO_DO, change, edit, ok, stored

pytestmark = pytest.mark.runtime


def archive(scene: Scene) -> httpx.Response:
    return scene.manager.send("POST", f"/api/customers/{scene.x}/archive")


def during(
    scene: Scene, holder: Callable[[], httpx.Response], write: Callable[[], httpx.Response]
) -> tuple[httpx.Response, httpx.Response, bool, bool]:
    """`holder` held at `BEFORE_ACTIONS`, `write` started against it, then the holder released
    once the write waits on a row lock or has answered: both answers, whether a row-lock wait was
    seen, and whether the write had answered while the holder was still held."""
    with paused(scene.pg, BEFORE_ACTIONS) as release, ThreadPoolExecutor(max_workers=2) as pool:
        holding = pool.submit(holder)
        held(scene.pg)
        written = pool.submit(write)
        try:
            seen = row_lock_wait_or_answer(scene.pg, written)
            answered_while_held = written.done() and not holding.done()
        finally:
            release()
        return (
            holding.result(timeout=WAIT_SECONDS),
            written.result(timeout=WAIT_SECONDS),
            seen,
            answered_while_held,
        )


def test_qa_c54_a_reopen_is_not_held_by_an_archive_of_its_customer_in_flight(
    scene: Scene,
) -> None:
    archived, written, seen, answered_while_held = during(
        scene, lambda: archive(scene), lambda: change(scene.rep_a, scene.d, TO_DO)
    )
    assert not seen, "the reopen waited on a row lock held by the archive"
    assert answered_while_held, "the reopen was answered only after the archive"
    assert ok(written)["status"] == TO_DO
    assert archived.status_code == 200, archived.text[:300]
    assert stored(scene.pg, scene.d)["status"] == CANCELLED


def test_qa_c54_an_edit_is_not_held_by_an_archive_of_its_customer_in_flight(
    scene: Scene,
) -> None:
    archived, written, seen, answered_while_held = during(
        scene, lambda: archive(scene), lambda: edit(scene.rep_a, scene.d, EDIT)
    )
    assert not seen, "the edit waited on a row lock held by the archive"
    assert answered_while_held, "the edit was answered only after the archive"
    assert ok(written)["description"] == EDIT["description"]
    assert archived.status_code == 200, archived.text[:300]
    assert stored(scene.pg, scene.d)["status"] == DONE


def test_qa_c54_contrast_the_same_reopen_is_held_by_a_reassignment_of_its_customer(
    scene: Scene,
) -> None:
    reassigned, written, seen, answered_while_held = during(
        scene,
        lambda: reassign(scene.manager, [scene.x], REP_B),
        lambda: change(scene.rep_a, scene.d, TO_DO),
    )
    assert seen, "the reopen did not wait for the reassignment"
    assert not answered_while_held
    moved(reassigned)
    assert answer(written) == answer(change(scene.rep_a, NOWHERE, TO_DO))
    assert stored(scene.pg, scene.d)["status"] == DONE
    assert owners(scene.pg, "action")[scene.d] == REP_A
