"""#297 and #307: a visit cancel, a customer edit, archive and restore, and a note edit decide on
their read-back before they commit. With the read-back emptied the request fails on the store's own
guard, answered 500, and no table changes. Contrast: the same request, its read-back left as it is,
is stored.

Runtime, on real PostgreSQL 18 and the OIDC stub; every value is synthetic.
"""

from datetime import timedelta

import httpx
import pytest

from tests.runtime.eko301.conftest import MANAGER, REP_A, Crm, customer_url
from tests.runtime.eko303.conftest import body
from tests.runtime.eko307.conftest import NOW, plant_customer, plant_visit, snapshot
from tests.runtime.eko402.conftest import cancel
from tests.runtime.eko403.conftest import edit_note, plant_note
from tests.runtime.eko404.conftest import plant_action
from tests.runtime.eko408.conftest import Unhandled
from tests.runtime.eko412.conftest import emptied

pytestmark = pytest.mark.runtime

CUSTOMER_READ = "SELECT customer.id, customer.name, "
CASES = {
    "cancel": ("UPDATE visit SET ", "SELECT visit.id, visit.starts_at, ", "a cancelled visit"),
    "edit": ("UPDATE customer SET ", CUSTOMER_READ, "an edited customer"),
    "archive": ("UPDATE customer SET ", CUSTOMER_READ, "an archived customer"),
    "restore": ("UPDATE customer SET ", CUSTOMER_READ, "a restored customer"),
    "note edit": ("UPDATE note SET ", "SELECT note.id, ", "an edited note"),
}


class Scene:
    """Rep A's customer with a future visit, a note and an open action; the rep logged in."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.rep = crm.login(REP_A, ["rep"])
        crm.login(MANAGER, ["manager"])
        self.customer = plant_customer(crm.pg, REP_A, "Gospodarstwo 412")
        starts = NOW + timedelta(days=2)
        self.visit = plant_visit(crm.pg, REP_A, self.customer, starts, starts + timedelta(hours=1))
        self.note = plant_note(crm.pg, REP_A, self.customer, "Notatka 412")
        plant_action(crm.pg, self.note, REP_A, REP_A)

    def prepare(self, operation: str) -> None:
        if operation == "restore":
            archived = self.rep.send("POST", f"{customer_url(self.customer)}/archive")
            assert archived.status_code == 200, archived.text[:300]

    def send(self, operation: str) -> httpx.Response:
        if operation == "cancel":
            return cancel(self.rep, self.visit)
        if operation == "note edit":
            return edit_note(self.rep, self.note, {"text": "Notatka 412 zmieniona"})
        if operation == "edit":
            changed = body("Gospodarstwo 412 zmienione", None)
            return self.rep.send("PUT", customer_url(self.customer), json=changed)
        return self.rep.send("POST", f"{customer_url(self.customer)}/{operation}")


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.mark.parametrize("operation", CASES)
def test_297_307_an_empty_read_back_stores_nothing(
    scene: Scene, unhandled: Unhandled, operation: str
) -> None:
    write, read, what = CASES[operation]
    scene.prepare(operation)
    before = snapshot(scene.crm.pg)
    with emptied(scene.crm, write, read) as hook:
        answered = scene.send(operation)
    assert hook.fired == 1
    assert snapshot(scene.crm.pg) == before
    assert answered.status_code == 500
    assert unhandled.failures == [(RuntimeError, f"{what} could not be read back")]


@pytest.mark.parametrize("operation", CASES)
def test_297_307_contrast_the_same_request_is_stored(
    scene: Scene, unhandled: Unhandled, operation: str
) -> None:
    scene.prepare(operation)
    before = snapshot(scene.crm.pg)
    answered = scene.send(operation)
    assert answered.status_code == 200, answered.text[:300]
    assert snapshot(scene.crm.pg) != before
    assert unhandled.failures == []
