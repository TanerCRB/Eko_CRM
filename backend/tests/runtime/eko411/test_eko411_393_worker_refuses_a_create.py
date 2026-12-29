"""#393: the worker sends no create for a visit whose customer is archived or no longer the visit
owner's, whichever job would create it. The refusal is recorded: the job ends, the visit is flagged
Unsynchronised, the event record stays unconfirmed. An archive in flight is waited for. The customer
row is not held while Google is called. Contrast, one element changed: the customer active and the
visit owner's, the ended visit's create is sent.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from collections.abc import Callable
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko411.conftest import (
    HOLD_VISIT,
    archive_call,
    edit_call,
    interleaved,
    reassign_call,
    sent_for,
)
from tests.runtime.eko502.conftest import Mirror, jobs_of, make_customer, plan, records, stored_flag
from tests.runtime.eko504.conftest import (
    after_the_end,
    decide_reschedule,
    deleted_in_google,
    drain,
    linked,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-393-411"
LATER = {"start": ("2026-12-03", "10:00"), "end": ("2026-12-03", "11:00")}

Change = Callable[[Browser, str], Any]


def reassign_away(manager: Browser, customer_id: str) -> Any:
    return reassign_call(manager, customer_id, REP_B)


def assert_refused(mirror: Mirror, visit_id: str) -> None:
    assert sent_for(mirror, visit_id) == []
    assert [found["state"] for found in records(mirror.pg, visit_id)][-1] == "pending"
    assert jobs_of(mirror.pg, visit_id) == []
    assert stored_flag(mirror.pg, visit_id) is True


def ended_with_a_create_queued(mirror: Mirror, edited: bool = False) -> tuple[str, str]:
    """A visit planned while the worker is down and ended since, its create still queued, with
    `edited` an update behind it: the customer and the visit."""
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    visit_id = plan(rep, customer_id)
    if edited:
        changed = edit_call(rep, visit_id, ("2026-11-30", "12:00"), ("2026-11-30", "13:00"))
        assert changed.status_code == 200, changed.text[:300]
    mirror.login(REP_B, ["rep"])
    after_the_end(mirror, REP_A, ["rep"])
    mirror.calendar.forget()
    return customer_id, visit_id


@pytest.mark.parametrize("edited", [False, True], ids=["create", "create-then-update"])
@pytest.mark.parametrize(
    ("change", "done"), [(archive_call, 200), (reassign_away, 204)], ids=["archived", "reassigned"]
)
def test_393_no_event_is_created(mirror: Mirror, change: Change, done: int, edited: bool) -> None:
    customer_id, visit_id = ended_with_a_create_queued(mirror, edited)
    changed = change(mirror.login(MANAGER, ["manager"]), customer_id)
    assert changed.status_code == done, changed.text[:300]

    drain(mirror)

    assert_refused(mirror, visit_id)


def test_393_contrast_the_ended_visit_of_an_active_own_customer_is_created(mirror: Mirror) -> None:
    _, visit_id = ended_with_a_create_queued(mirror)

    drain(mirror)

    assert len(sent_for(mirror, visit_id)) == 1
    assert [found["state"] for found in records(mirror.pg, visit_id)] == ["confirmed"]
    assert stored_flag(mirror.pg, visit_id) is not True


@pytest.mark.parametrize(
    ("change", "done"), [(archive_call, 200), (reassign_away, 204)], ids=["archive", "reassignment"]
)
def test_393_the_worker_waits_for_an_operation_in_flight(
    mirror: Mirror, change: Change, done: int
) -> None:
    customer_id, visit_id = ended_with_a_create_queued(mirror)
    held = plan(mirror.login(REP_A, ["rep"]), customer_id, **LATER)
    manager = mirror.login(MANAGER, ["manager"])

    changed, _, waited = interleaved(
        mirror.pg,
        HOLD_VISIT,
        (held,),
        lambda: change(manager, customer_id),
        lambda: mirror.run(),
    )
    drain(mirror)

    assert changed.status_code == done, changed.text[:300]
    assert waited is True
    assert_refused(mirror, visit_id)


def test_393_a_decision_on_another_reps_customer_is_saved_but_not_mirrored(mirror: Mirror) -> None:
    both = linked(mirror, REP_A, ["rep", "manager"], GRANT)
    customer_id = make_customer(both)
    visit_id, _ = deleted_in_google(mirror, both, GRANT, customer_id)
    mirror.login(REP_B, ["rep"])
    both = after_the_end(mirror, REP_A, ["rep", "manager"])
    moved = reassign_away(both, customer_id)
    assert moved.status_code == 204, moved.text[:300]

    decided = decide_reschedule(both, visit_id)
    drain(mirror)

    assert decided.status_code == 200, decided.text[:300]
    assert_refused(mirror, visit_id)


def test_393_the_customer_row_is_free_while_google_is_called(mirror: Mirror) -> None:
    customer_id, visit_id = ended_with_a_create_queued(mirror)
    real = mirror.app.state.calendar_provider
    called = []

    class Watching:
        def __getattr__(self, name: str) -> Any:
            return getattr(real, name)

        def create_event(self, *args: Any) -> Any:
            free = "SELECT 1 FROM customer WHERE id = %s FOR UPDATE NOWAIT"
            called.append(mirror.pg.rows(free, (customer_id,)))
            return real.create_event(*args)

    mirror.run(Watching())

    assert called == [[(1,)]]
    assert len(sent_for(mirror, visit_id)) == 1
