"""EKO-4-04 K-01 (ACT-1, ACC-4, ACC-5, ACC-6, ACC-8, PRH-4, PRH-6; the EKO-4-04 addendum's
ADR-0003-C47; gate 1 G-1 A, G-3 A, G-5 A): an action is created only from a note the caller wrote
and can see. Its owner is the note's author, or the customer's owner when the caller's verified
token holds `manager`; its author is the caller; its manager mark is set exactly when that token
held `manager`.

Two mechanisms decide a create: the note scope (can the caller see the note) and the note's
authorship (did the caller write it). Only the answer shows the scope at work: rep B naming rep
A's note gets an answer byte-equal to an identifier that exists nowhere, never a 403 that admits
the note exists. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    ROLE_LESS,
    Crm,
)
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko401.conftest import (
    NOT_FOUND,
    NOT_PERMITTED,
    answer,
    customer,
    planned_id,
    status_and_json,
    visit_body,
)
from tests.runtime.eko402.conftest import cancel, ok
from tests.runtime.eko403.conftest import set_display_name
from tests.runtime.eko404.conftest import (
    NOWHERE,
    SORTED_ACTION_KEYS,
    TO_DO,
    action_count,
    action_rows,
    body,
    change_count,
    create,
    created,
    created_id,
    ids,
    of_note,
    own_note,
    read,
    stored,
    visit_note,
)

pytestmark = pytest.mark.runtime

# 10:00 to 11:00 Warsaw (CET) on PAST_DAY has ended at NOW; LATER_DAY's visits are ahead.
PAST_DAY, LATER_DAY = "2026-11-30", "2026-12-04"
NOW = datetime(2026, 12, 1, 9, 15, tzinfo=UTC)
NAMES = {
    REP_A: "Anna Akcyjna",
    REP_B: "Bartosz Obcy",
    MANAGER: "Marek Kierownik",
    REP_AND_MANAGER: "Bożena Obie",
}


class Scene:
    """Rep A's customer with a Planned, a Held and a Cancelled visit, a note on each and a
    customer-level note; the manager's note on rep A's customer; rep B's customer and note; the
    `rep`+`manager` caller's own customer, and its notes there and on rep B's customer; and the
    refused callers."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(datetime(2026, 11, 30, 7, 0, tzinfo=UTC))
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        self.role_less = crm.login(ROLE_LESS, [])
        self.anonymous = crm.open_browser(crm.app)
        for subject, name in NAMES.items():
            set_display_name(crm.pg, subject, name)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K01 404 A")
        planned = planned_id(
            self.rep_a, visit_body(self.customer_a, (LATER_DAY, "10:00"), (LATER_DAY, "11:00"))
        )
        held = planned_id(
            self.rep_a, visit_body(self.customer_a, (PAST_DAY, "10:00"), (PAST_DAY, "11:00"))
        )
        cancelled = planned_id(
            self.rep_a, visit_body(self.customer_a, (LATER_DAY, "12:00"), (LATER_DAY, "13:00"))
        )
        ok(cancel(self.rep_a, cancelled))
        self.visit_notes = {
            "planned": visit_note(self.rep_a, planned),
            "held": visit_note(self.rep_a, held),
            "cancelled": visit_note(self.rep_a, cancelled),
        }
        self.note_a = own_note(self.rep_a, self.customer_a, "Notatka klienta A")
        self.manager_note = own_note(self.manager, self.customer_a, "Notatka kierownika")
        self.customer_b = customer(self.rep_b, "Gospodarstwo K01 404 B")
        self.note_b = own_note(self.rep_b, self.customer_b, "Notatka B")
        self.customer_both = customer(self.both, "Gospodarstwo K01 404 obie")
        self.both_own_note = own_note(self.both, self.customer_both, "Obie u siebie")
        self.both_note_on_b = own_note(self.both, self.customer_b, "Obie u B")
        self.clock.at = NOW


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def created_at(shown: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(shown["created_at"])


def test_k01_a_rep_creates_an_action_from_each_of_its_own_notes(scene: Scene) -> None:
    sources = {**scene.visit_notes, "customer": scene.note_a}
    for label, note_id in sources.items():
        shown = created(create(scene.rep_a, body(note_id, f"Zadanie {label}")))
        assert sorted(shown) == SORTED_ACTION_KEYS, label
        for action in (shown, ok(read(scene.rep_a, shown["id"]))):
            assert action["note_id"] == note_id, label
            assert action["customer_id"] == scene.customer_a, label
            assert action["description"] == f"Zadanie {label}", label
            assert action["status"] == TO_DO, label
            assert action["due_date"] is None, label
            assert action["overdue"] is False, label
            assert action["by_manager"] is False, label
            assert (action["owner_name"], action["author_name"]) == (NAMES[REP_A],) * 2, label
            assert (action["owned_by_caller"], action["authored_by_caller"]) == (True, True)
            assert created_at(action) == NOW, label
        assert shown["id"] in ids(of_note(scene.rep_a, note_id)), label
        row = stored(scene.crm.pg, shown["id"])
        assert (row["owner_subject"], row["author_subject"]) == (REP_A, REP_A), label
        assert (row["note_id"], row["customer_id"]) == (note_id, scene.customer_a), label
        assert (row["status"], row["by_manager"], row["created_at"]) == (TO_DO, False, NOW)
    # A new action has no status change (G-11 A).
    assert change_count(scene.crm.pg) == 0


def test_k01_the_manager_creates_from_its_own_note_and_the_customer_owner_owns_it(
    scene: Scene,
) -> None:
    shown = created(create(scene.manager, body(scene.manager_note, "Zadanie kierownika")))
    assert (shown["by_manager"], shown["owner_name"], shown["author_name"]) == (
        True,
        NAMES[REP_A],
        NAMES[MANAGER],
    )
    assert (shown["owned_by_caller"], shown["authored_by_caller"]) == (False, True)
    row = stored(scene.crm.pg, shown["id"])
    assert (row["owner_subject"], row["author_subject"], row["by_manager"]) == (
        REP_A,
        MANAGER,
        True,
    )
    # The owner reads it as its own, marked as the manager's.
    as_owner = ok(read(scene.rep_a, shown["id"]))
    assert (as_owner["owned_by_caller"], as_owner["authored_by_caller"]) == (True, False)
    assert as_owner["by_manager"] is True


def test_k01_the_rep_and_manager_caller_creates_for_the_customer_owner_and_is_marked(
    scene: Scene,
) -> None:
    on_b = created(create(scene.both, body(scene.both_note_on_b, "Obie u B")))
    own = created(create(scene.both, body(scene.both_own_note, "Obie u siebie")))
    assert stored(scene.crm.pg, on_b["id"])["owner_subject"] == REP_B
    assert stored(scene.crm.pg, own["id"])["owner_subject"] == REP_AND_MANAGER
    assert on_b["by_manager"] is True
    assert own["by_manager"] is True
    assert (own["owned_by_caller"], on_b["owned_by_caller"]) == (True, False)
    assert stored(scene.crm.pg, on_b["id"])["author_subject"] == REP_AND_MANAGER


def test_k01_refusals_store_nothing(scene: Scene) -> None:
    before = action_rows(scene.crm.pg)
    missing = create(scene.rep_a, {"description": "Bez notatki"})
    assert missing.status_code == 422
    assert [e["loc"] for e in missing.json()["detail"]] == [["body", "note_id"]]
    null = create(scene.rep_a, {"note_id": None, "description": "Bez notatki"})
    assert null.status_code == 422
    malformed = create(scene.rep_a, body("nie-uuid"))
    assert malformed.status_code == 422
    assert [e["loc"] for e in malformed.json()["detail"]] == [["body", "note_id"]]
    nowhere = create(scene.rep_a, body(NOWHERE))
    assert status_and_json(nowhere) == NOT_FOUND
    # The manager can read rep A's note, so its refusal is not the missing record's answer.
    assert status_and_json(create(scene.manager, body(scene.note_a))) == NOT_PERMITTED
    # Rep A can read the manager's note on its own customer, but did not write it.
    assert status_and_json(create(scene.rep_a, body(scene.manager_note))) == NOT_PERMITTED
    for caller in (scene.admin, scene.role_less):
        assert create(caller, body(scene.note_a)).status_code == 403
        assert create(caller, body(NOWHERE)).status_code == 403
    assert create(scene.anonymous, body(scene.note_a)).status_code == 401
    assert action_rows(scene.crm.pg) == before
    assert action_count(scene.crm.pg) == 0


def test_k01_contrast_rep_b_naming_rep_a_note_is_answered_as_an_identifier_that_exists_nowhere(
    scene: Scene,
) -> None:
    refused = create(scene.rep_b, body(scene.note_a))
    assert refused.status_code == 404
    assert answer(refused) == answer(create(scene.rep_b, body(NOWHERE)))
    for note_id in scene.visit_notes.values():
        assert answer(create(scene.rep_b, body(note_id))) == answer(refused)
    assert action_count(scene.crm.pg) == 0
    # Contrast: one element changes, the caller; rep A's create on the same note succeeds.
    created_id(create(scene.rep_a, body(scene.note_a)))
    assert action_count(scene.crm.pg) == 1


def test_k01_contrast_the_manager_succeeds_from_its_own_note_and_not_from_rep_a_note(
    scene: Scene,
) -> None:
    assert status_and_json(create(scene.manager, body(scene.note_a))) == NOT_PERMITTED
    assert action_count(scene.crm.pg) == 0
    # One element changes, the note's author: same customer, same caller.
    created_id(create(scene.manager, body(scene.manager_note)))
    assert action_count(scene.crm.pg) == 1


def test_k01_edge_two_submissions_from_one_note_are_two_actions(scene: Scene) -> None:
    first = created_id(create(scene.rep_a, body(scene.note_a, "Ta sama")))
    second = created_id(create(scene.rep_a, body(scene.note_a, "Ta sama")))
    assert first != second
    assert ids(of_note(scene.rep_a, scene.note_a)) == {first, second}


def test_k01_edge_a_note_on_an_archived_own_customer_accepts_an_action(scene: Scene) -> None:
    archived = customer(scene.rep_a, "Gospodarstwo K01 404 archiwum")
    note_id = own_note(scene.rep_a, archived, "Notatka archiwum")
    assert archive(scene.rep_a, archived).status_code == 200
    shown = created(create(scene.rep_a, body(note_id, "Po archiwizacji")))
    assert shown["customer_id"] == archived


def test_k01_edge_a_note_on_a_cancelled_visit_accepts_an_action(scene: Scene) -> None:
    shown = created(create(scene.rep_a, body(scene.visit_notes["cancelled"])))
    assert shown["note_id"] == scene.visit_notes["cancelled"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("owner", REP_B),
        ("owner_subject", REP_B),
        ("author", REP_B),
        ("author_subject", REP_B),
        ("status", "done"),
        ("by_manager", True),
        ("created_at", "2026-01-01T00:00:00Z"),
        ("overdue", True),
        ("customer_id", NOWHERE),
        ("id", NOWHERE),
    ],
)
def test_k01_edge_a_body_naming_more_than_the_note_description_and_due_date_is_refused(
    scene: Scene, field: str, value: Any
) -> None:
    for caller, note_id in ((scene.rep_a, scene.note_a), (scene.manager, scene.manager_note)):
        refused = create(caller, {**body(note_id), field: value})
        assert refused.status_code == 422, field
        assert [e["type"] for e in refused.json()["detail"]] == ["extra_forbidden"], field
    assert action_count(scene.crm.pg) == 0
