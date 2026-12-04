"""EKO-3-07, Reviewer finding R-02, QA contrast (the action create's read-back before its commit
is a guard of its own: an action whose read-back misses is answered an error and never stored).

The race test of R-01/R-02 cannot reach the read-back on its own: with the note's customer locked
`FOR KEY SHARE` before the insert, the insert and the read-back judge the same committed owner. A
test-only trigger on `action` moves the action's customer to rep B inside the create's own
transaction, right after the insert: the state an unlocked create meets when a reassignment commits
between its insert and its read-back. A rep's create must answer an error and store nothing; the
trigger's write rolls back with it. The contrast is the same create without the trigger; only the
trigger differs. A second contrast pins the manager's action owner without a reassignment: the
race test of R-02 checks only the status of its own contrast, so this one shows that, with
nothing racing, the same manager's create gives the customer's current owner, rep A. Runtime,
on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import NOW, owners, plant_customer
from tests.runtime.eko403.conftest import plant_note
from tests.runtime.eko404.conftest import body, create
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime


class Scene:
    """Rep A's customer X with a note of A's on it; A and B logged in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        self.x = plant_customer(crm.pg, REP_A, "Gospodarstwo QA R02")
        self.note = plant_note(crm.pg, REP_A, self.x, "Notatka QA R02")


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


@contextmanager
def moved_under_the_insert(pg: Postgres) -> Iterator[None]:
    """A trigger moving each inserted action's customer to rep B."""
    with pg.connect() as connection:
        connection.execute(
            sql.SQL(
                "CREATE FUNCTION eko307_qa_r02_move() RETURNS trigger LANGUAGE plpgsql AS $$ "
                "BEGIN UPDATE customer SET owner_subject = {b} WHERE id = NEW.customer_id; "
                "RETURN NEW; END $$"
            ).format(b=sql.Literal(REP_B))
        )
        connection.execute(
            "CREATE TRIGGER eko307_qa_r02_move AFTER INSERT ON action "
            "FOR EACH ROW EXECUTE FUNCTION eko307_qa_r02_move()"
        )
    try:
        yield
    finally:
        with pg.connect() as connection:
            connection.execute("DROP TRIGGER IF EXISTS eko307_qa_r02_move ON action")
            connection.execute("DROP FUNCTION IF EXISTS eko307_qa_r02_move()")


def action_ids(pg: Postgres) -> set[str]:
    return {identifier for (identifier,) in pg.rows("SELECT id::text FROM action")}


def test_r02_qa_an_action_whose_read_back_misses_is_answered_an_error_and_not_stored(
    scene: Scene,
) -> None:
    pg = scene.crm.pg
    before = action_ids(pg)
    with moved_under_the_insert(pg):
        created = create(scene.rep_a, body(scene.note, "Akcja QA R02"))
    assert created.status_code >= 500, created.text[:300]
    assert action_ids(pg) == before
    assert owners(pg, "customer")[scene.x] == REP_A


def test_r02_qa_contrast_without_the_move_the_same_action_is_stored(scene: Scene) -> None:
    pg = scene.crm.pg
    before = action_ids(pg)
    created = create(scene.rep_a, body(scene.note, "Akcja QA R02"))
    assert created.status_code == 201, created.text[:300]
    assert action_ids(pg) - before == {created.json()["id"]}


def test_r02_qa_contrast_a_managers_action_without_a_race_is_owned_by_the_customers_owner(
    crm: Crm, clock: FakeClock
) -> None:
    assert clock.at == NOW
    crm.login(REP_A, ["rep"])
    manager = crm.login(MANAGER, ["manager"])
    x = plant_customer(crm.pg, REP_A, "Gospodarstwo QA R02 M")
    note = plant_note(crm.pg, MANAGER, x, "Notatka kierownika QA R02", by_manager=True)
    created = create(manager, body(note, "Akcja kierownika QA R02"))
    assert created.status_code == 201, created.text[:300]
    assert owners(crm.pg, "action")[created.json()["id"]] == REP_A
