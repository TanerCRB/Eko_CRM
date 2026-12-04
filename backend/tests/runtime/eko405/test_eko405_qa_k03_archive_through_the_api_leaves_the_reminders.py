"""EKO-4-05 K-03 archived-customer edge and K-01 status exclusion, after EKO-4-06 (QA contrast).

The K-03 edge archives by SQL, so no archive side effect reaches it: it shows that an archived
customer alone takes no action out of the reminders. Since EKO-4-06 an archive through the API also
sets the customer's open actions to Cancelled in the same transaction, and a Cancelled action is not
due (K-01). This test holds both routes side by side, on two customers of rep A that differ only in
how they were archived, so the edge keeps its meaning and the interaction is pinned. Runtime, on
real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import pytest

from app.domain.actions import ActionStatus
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404.conftest import body, create, created_id, own_note
from tests.runtime.eko405.conftest import PAST, World, due_ids, reminders

pytestmark = pytest.mark.runtime


def stored_status(world: World, action_id: str) -> str:
    [(status,)] = world.crm.pg.rows("SELECT status FROM action WHERE id = %s", (action_id,))
    return str(status)


def test_k03_qa_archive_through_the_api_leaves_the_reminders_archive_by_sql_does_not(
    world: World,
) -> None:
    # A second own customer of rep A with one own action due: the SQL half of the contrast.
    by_sql = customer(world.rep_a, "Gospodarstwo QA 405 archiwum SQL")
    sql_note = own_note(world.rep_a, by_sql, "Notatka QA 405")
    kept = created_id(create(world.rep_a, body(sql_note, "Zostaje QA 405", due_date=PAST)))
    assert set(due_ids(reminders(world.rep_a))) == world.expected["rep_a"] | {kept}
    assert set(due_ids(reminders(world.manager))) == {world.m1}

    world.crm.pg.rows(
        "UPDATE customer SET archived_at = '2026-11-30T12:00:00Z' WHERE id = %s RETURNING id",
        (by_sql,),
    )
    archived = archive(world.rep_a, world.customer_a)
    assert archived.status_code == 200, archived.text[:300]

    stored = world.crm.pg.rows(
        "SELECT id::text, archived_at IS NOT NULL FROM customer WHERE id IN (%s, %s)",
        (by_sql, world.customer_a),
    )
    assert sorted(stored) == sorted([(by_sql, True), (world.customer_a, True)])
    # The API route cancelled A1 and M1 (EKO-4-06); the SQL route left its action open.
    assert stored_status(world, world.a1) == ActionStatus.CANCELLED.value
    assert stored_status(world, world.m1) == ActionStatus.CANCELLED.value
    assert stored_status(world, kept) == ActionStatus.TO_DO.value

    assert due_ids(reminders(world.rep_a)) == [kept]
    assert due_ids(reminders(world.manager)) == []
