"""EKO-3-13 K-04 (ADR-0003-C47, C48, C49; ADR-0003-C54: the lookup of the action's customer only
picks the row to lock and never decides an answer; an identifier that names no action takes no
lock): outside any race, once a reassignment of X from A to B has committed, rep A's status change
or edit of an action of X is answered exactly as the same request on a well-formed identifier that
exists nowhere, nothing is written and no answer is 5xx. B, which owns X's moved open action, is
accepted. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.runtime.eko301.conftest import REP_B
from tests.runtime.eko307.conftest import NOWHERE, answer, moved, reassign, snapshot
from tests.runtime.eko313.conftest import EDIT, Scene
from tests.runtime.eko404.conftest import (
    IN_PROGRESS,
    TO_DO,
    body,
    change,
    create,
    created_id,
    edit,
    ok,
)

pytestmark = pytest.mark.runtime


@pytest.fixture
def after(scene: Scene) -> Scene:
    moved(reassign(scene.manager, [scene.x], REP_B))
    return scene


def requests(scene: Scene) -> dict[str, tuple[str, Callable[[str], httpx.Response]]]:
    """Each refused request: the action of X it names, and the request on any identifier."""
    a = scene.rep_a
    return {
        "Done to To do": (scene.d, lambda action: change(a, action, TO_DO)),
        "Cancelled to To do": (scene.e, lambda action: change(a, action, TO_DO)),
        "To do to In progress": (scene.o, lambda action: change(a, action, IN_PROGRESS)),
        "edit of Done": (scene.d, lambda action: edit(a, action, EDIT)),
        "edit of To do": (scene.o, lambda action: edit(a, action, EDIT)),
    }


REQUESTS = [
    "Done to To do",
    "Cancelled to To do",
    "To do to In progress",
    "edit of Done",
    "edit of To do",
]


@pytest.mark.parametrize("kind", REQUESTS)
def test_k04_a_write_on_a_customer_no_longer_the_reps_equals_one_on_no_action(
    after: Scene, kind: str
) -> None:
    action, send = requests(after)[kind]
    before = snapshot(after.pg)
    refused = send(action)
    nowhere = send(NOWHERE)
    assert nowhere.status_code == 404, nowhere.text[:300]
    assert answer(refused) == answer(nowhere), refused.text[:300]
    assert snapshot(after.pg) == before


def test_k04_contrast_the_new_owner_writes_on_the_customer(after: Scene) -> None:
    """B's status change of the open action moved to it, and B's edit of an action it owns and
    wrote on X (an edit needs the owner and the author, ADR-0003-C49), are accepted."""
    assert ok(change(after.rep_b, after.o, IN_PROGRESS))["status"] == IN_PROGRESS
    note = after.rep_b.send("POST", f"/api/customers/{after.x}/notes", json={"text": "Notatka B"})
    assert note.status_code == 201, note.text[:300]
    own = created_id(create(after.rep_b, body(note.json()["id"], "Akcja B")))
    assert ok(edit(after.rep_b, own, EDIT))["description"] == EDIT["description"]
