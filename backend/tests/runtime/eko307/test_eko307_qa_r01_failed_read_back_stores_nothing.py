"""EKO-3-07, Reviewer finding R-01, QA contrast (the fix's second half: a note create raises on a
failed read-back before its commit, so a note the rep is told failed is never stored).

The race test of R-01 cannot reach this ordering on its own: with the customer row locked `FOR KEY
SHARE`, the read-back never misses, so moving `commit()` back before the check leaves it green.
Here a test-only trigger on `note` moves the note's customer and its visits to rep B inside the
create's own transaction, right after the insert: the state an unlocked create meets when a
reassignment commits between its insert and its read-back. The create must answer an error and
store nothing; the trigger's own writes roll back with it. The contrast is the same create without
the trigger; only the trigger differs. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta

import httpx
import pytest
from psycopg import sql

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, REP_B, Crm
from tests.runtime.eko307.conftest import NOW, owners, plant_customer, plant_visit
from tests.runtime.eko403.conftest import add_to_customer, add_to_visit
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

KINDS = ["note on the customer", "note on a future visit"]


class Scene:
    """Rep A's customer X with a future visit F of A's; A and B logged in."""

    def __init__(self, crm: Crm, clock: FakeClock) -> None:
        assert clock.at == NOW
        self.crm = crm
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        crm.login(REP_B, ["rep"])
        self.x = plant_customer(crm.pg, REP_A, "Gospodarstwo QA R01")
        starts = NOW + timedelta(days=2)
        self.f = plant_visit(crm.pg, REP_A, self.x, starts, starts + timedelta(hours=1))

    def creates(self) -> dict[str, Callable[[], httpx.Response]]:
        return {
            "note on the customer": lambda: add_to_customer(
                self.rep_a, self.x, {"text": "Notatka QA R01"}
            ),
            "note on a future visit": lambda: add_to_visit(
                self.rep_a, self.f, {"text": "Notatka QA R01 na wizycie"}
            ),
        }


@pytest.fixture
def scene(crm: Crm, clock: FakeClock) -> Scene:
    return Scene(crm, clock)


@contextmanager
def moved_under_the_insert(pg: Postgres) -> Iterator[None]:
    """A trigger moving each inserted note's customer, and that customer's visits, to rep B."""
    with pg.connect() as connection:
        connection.execute(
            sql.SQL(
                "CREATE FUNCTION eko307_qa_r01_move() RETURNS trigger LANGUAGE plpgsql AS $$ "
                "BEGIN UPDATE customer SET owner_subject = {b} WHERE id = NEW.customer_id; "
                "UPDATE visit SET owner_subject = {b} WHERE customer_id = NEW.customer_id; "
                "RETURN NEW; END $$"
            ).format(b=sql.Literal(REP_B))
        )
        connection.execute(
            "CREATE TRIGGER eko307_qa_r01_move AFTER INSERT ON note "
            "FOR EACH ROW EXECUTE FUNCTION eko307_qa_r01_move()"
        )
    try:
        yield
    finally:
        with pg.connect() as connection:
            connection.execute("DROP TRIGGER IF EXISTS eko307_qa_r01_move ON note")
            connection.execute("DROP FUNCTION IF EXISTS eko307_qa_r01_move()")


def note_ids(pg: Postgres) -> set[str]:
    return {identifier for (identifier,) in pg.rows("SELECT id::text FROM note")}


@pytest.mark.parametrize("kind", KINDS)
def test_r01_qa_a_note_whose_read_back_misses_is_answered_an_error_and_not_stored(
    scene: Scene, kind: str
) -> None:
    pg = scene.crm.pg
    before = note_ids(pg)
    with moved_under_the_insert(pg):
        created = scene.creates()[kind]()
    assert created.status_code >= 500, created.text[:300]
    assert note_ids(pg) == before
    assert owners(pg, "customer")[scene.x] == REP_A
    assert owners(pg, "visit")[scene.f] == REP_A


@pytest.mark.parametrize("kind", KINDS)
def test_r01_qa_contrast_without_the_move_the_same_note_is_stored(scene: Scene, kind: str) -> None:
    pg = scene.crm.pg
    before = note_ids(pg)
    created = scene.creates()[kind]()
    assert created.status_code == 201, created.text[:300]
    assert note_ids(pg) - before == {created.json()["id"]}
