"""EKO-4-03 K-01 (NOT-1, NOT-2, ACC-4, ACC-5, ACC-7, ACC-8; ADR-0003-C45 with C33's create clause
restated; gate 1 G-1, G-2, G-5, G-6, G-7, G-8 A): a note is added only where the caller may write
it, stored linked to the customer, with the caller as author and the manager mark exactly when
the verified token held `manager`.

A note on a visit is written under the caller's own records for every caller (`rep` needed); a
note on a customer under the visibility scope. The mark is shown and read by no decision. Runtime,
on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import json
from datetime import UTC, datetime
from typing import Any

import httpx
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
    NOT_PERMITTED,
    answer,
    customer,
    planned_id,
    read_visit,
    status_and_json,
    visit_body,
)
from tests.runtime.eko402.conftest import DAY, cancel, ok, reschedule, times_body
from tests.runtime.eko403.conftest import (
    NOTE_KEYS,
    NOWHERE,
    add_to_customer,
    add_to_visit,
    added,
    added_id,
    customer_notes,
    drop_display_name_copy,
    edit_note,
    listed,
    listed_ids,
    note_count,
    note_rows,
    set_display_name,
    stored_note,
    visit_notes,
)

pytestmark = pytest.mark.runtime

# 10:00 to 11:00 Warsaw (CET) on DAY is 09:00Z to 10:00Z; the clock starts before it.
BEFORE = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
AFTER = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
LATER_DAY = "2026-12-04"
NAMES = {REP_A: "Anna Notatkowa", MANAGER: "Marek Kierownik", REP_AND_MANAGER: "Bożena Obie"}


def text(label: str) -> dict[str, str]:
    return {"text": f"Notatka K01 {label}"}


class Scene:
    """Rep A's visits in every state, its customer, rep B's own customer and visit, the manager,
    the `rep`+`manager` caller with its own customer and visit, and the refused callers."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(BEFORE)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        self.role_less = crm.login(ROLE_LESS, [])
        for subject, name in NAMES.items():
            set_display_name(crm.pg, subject, name)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K01 A")
        today = visit_body(self.customer_a, (DAY, "10:00"), (DAY, "11:00"))
        later = visit_body(self.customer_a, (LATER_DAY, "10:00"), (LATER_DAY, "11:00"))
        self.planned = planned_id(self.rep_a, later)
        self.held = planned_id(self.rep_a, today)
        self.cancelled = planned_id(self.rep_a, later)
        self.did_not_happen = planned_id(self.rep_a, today)
        self.moved = planned_id(self.rep_a, later)
        ok(cancel(self.rep_a, self.cancelled))
        ok(
            reschedule(
                self.rep_a, self.moved, times_body(("2026-12-05", "09:00"), ("2026-12-05", "10:00"))
            )
        )
        self.clock.at = AFTER
        ok(cancel(self.rep_a, self.did_not_happen))
        self.customer_b = customer(self.rep_b, "Gospodarstwo K01 B")
        self.visit_b = planned_id(
            self.rep_b, visit_body(self.customer_b, (LATER_DAY, "10:00"), (LATER_DAY, "11:00"))
        )
        self.customer_both = customer(self.both, "Gospodarstwo K01 obie role")
        self.visit_both = planned_id(
            self.both, visit_body(self.customer_both, (LATER_DAY, "12:00"), (LATER_DAY, "13:00"))
        )

    def state(self, visit_id: str) -> tuple[str, bool]:
        shown = ok(read_visit(self.rep_a, visit_id))
        return shown["state"], shown["moved"]


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def created_at(shown: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(shown["created_at"])


def test_k01_a_rep_adds_a_note_to_its_own_visit_in_every_state(scene: Scene) -> None:
    states = {
        "planned": (scene.planned, ("planned", False)),
        "held": (scene.held, ("held", False)),
        "cancelled": (scene.cancelled, ("cancelled", False)),
        "did not happen": (scene.did_not_happen, ("cancelled", False)),
        "moved": (scene.moved, ("planned", True)),
    }
    for label, (visit_id, expected_state) in states.items():
        assert scene.state(visit_id) == expected_state, label
        shown = added(add_to_visit(scene.rep_a, visit_id, text(label)))
        assert sorted(shown) == NOTE_KEYS
        [listed_note] = listed(visit_notes(scene.rep_a, visit_id))
        for note in (shown, listed_note):
            assert note["customer_id"] == scene.customer_a, label
            assert note["visit_id"] == visit_id, label
            assert note["text"] == text(label)["text"], label
            assert note["by_manager"] is False, label
            assert note["author_name"] == NAMES[REP_A], label
            assert note["authored_by_caller"] is True, label
            assert created_at(note) == AFTER, label
        stored = stored_note(scene.crm.pg, shown["id"])
        assert stored["author_subject"] == REP_A, label
        assert stored["customer_id"] == scene.customer_a, label
        assert stored["created_at"] == AFTER, label


def test_k01_a_rep_adds_a_customer_level_note_to_its_own_customer(scene: Scene) -> None:
    shown = added(add_to_customer(scene.rep_a, scene.customer_a, text("klient")))
    assert (shown["customer_id"], shown["visit_id"], shown["by_manager"]) == (
        scene.customer_a,
        None,
        False,
    )
    assert stored_note(scene.crm.pg, shown["id"])["author_subject"] == REP_A
    assert shown["id"] in listed_ids(customer_notes(scene.rep_a, scene.customer_a))


def test_k01_the_manager_adds_a_customer_level_note_shown_with_the_mark(scene: Scene) -> None:
    shown = added(add_to_customer(scene.manager, scene.customer_a, text("kierownik")))
    assert (shown["visit_id"], shown["by_manager"], shown["author_name"]) == (
        None,
        True,
        NAMES[MANAGER],
    )
    assert stored_note(scene.crm.pg, shown["id"])["author_subject"] == MANAGER
    [as_rep_reads_it] = listed(customer_notes(scene.rep_a, scene.customer_a))
    assert (as_rep_reads_it["by_manager"], as_rep_reads_it["author_name"]) == (True, NAMES[MANAGER])


def test_k01_the_rep_and_manager_caller_marks_both_its_notes(scene: Scene) -> None:
    on_customer = added(add_to_customer(scene.both, scene.customer_a, text("obie klient")))
    on_visit = added(add_to_visit(scene.both, scene.visit_both, text("obie wizyta")))
    assert on_customer["by_manager"] is True
    assert on_visit["by_manager"] is True
    assert on_visit["customer_id"] == scene.customer_both
    for note in (on_customer, on_visit):
        assert stored_note(scene.crm.pg, note["id"])["author_subject"] == REP_AND_MANAGER
    # Contrast: the same add by a rep-only author carries no mark.
    assert added(add_to_customer(scene.rep_a, scene.customer_a, text("rep")))["by_manager"] is False


def comparable(response: httpx.Response, tampered: set[str]) -> tuple[Any, ...]:
    """The answer with the mark of each tampered note flipped back, and its headers but the
    correlation identifier and the length, which the mark's spelling changes."""
    status, _, headers = answer(response)
    kept = [h for h in headers if h[0] != "content-length"]
    body = response.json()
    if isinstance(body, dict) and isinstance(body.get("items"), list):
        for item in body["items"]:
            if item["id"] in tampered:
                item["by_manager"] = not item["by_manager"]
    return status, json.dumps(body, sort_keys=True), kept


def test_k01_a_mark_rewritten_in_the_database_changes_no_answer_but_the_mark(
    scene: Scene,
) -> None:
    rep_note = added_id(add_to_customer(scene.rep_a, scene.customer_a, text("rep")))
    manager_note = added_id(add_to_customer(scene.manager, scene.customer_a, text("kierownik")))

    def calls() -> list[httpx.Response]:
        return [
            customer_notes(scene.rep_a, scene.customer_a),
            customer_notes(scene.rep_b, scene.customer_a),
            customer_notes(scene.manager, scene.customer_a),
            edit_note(scene.manager, rep_note, {"text": "Zmiana kierownika"}),
            edit_note(scene.rep_a, manager_note, {"text": "Zmiana przedstawiciela"}),
            edit_note(scene.rep_b, rep_note, {"text": "Zmiana obcego"}),
        ]

    before = calls()
    assert [r.status_code for r in before] == [200, 404, 200, 403, 403, 404]
    scene.crm.pg.rows(
        "UPDATE note SET by_manager = NOT by_manager WHERE id IN (%s, %s) RETURNING id",
        (rep_note, manager_note),
    )
    after = calls()
    tampered = {rep_note, manager_note}
    assert [comparable(r, tampered) for r in after] == [comparable(r, set()) for r in before]
    # Contrast: the mark itself did change in the answers, so the rewrite reached them.
    marks = {n["id"]: n["by_manager"] for n in listed(after[0])}
    assert marks == {rep_note: True, manager_note: False}


def test_k01_contrast_rep_b_naming_rep_a_visit_or_customer_is_answered_as_nowhere(
    scene: Scene,
) -> None:
    before = note_rows(scene.crm.pg)
    pairs = [
        (add_to_visit, scene.planned),
        (add_to_visit, scene.cancelled),
        (add_to_customer, scene.customer_a),
    ]
    for add, identifier in pairs:
        refused = add(scene.rep_b, identifier, text("obcy"))
        assert refused.status_code == 404
        assert answer(refused) == answer(add(scene.rep_b, NOWHERE, text("obcy")))
    assert note_rows(scene.crm.pg) == before


def test_k01_contrast_a_manager_never_writes_on_a_rep_visit(scene: Scene) -> None:
    before = note_rows(scene.crm.pg)
    manager_only = add_to_visit(scene.manager, scene.planned, text("kierownik"))
    assert manager_only.status_code == 403
    both = add_to_visit(scene.both, scene.planned, text("obie"))
    assert status_and_json(both) == NOT_PERMITTED
    # It can read that visit, so the refusal is not the missing record's answer.
    assert read_visit(scene.both, scene.planned).status_code == 200
    assert status_and_json(add_to_visit(scene.both, NOWHERE, text("obie"))) == (
        404,
        {"detail": "not found"},
    )
    assert note_rows(scene.crm.pg) == before


def test_k01_contrast_the_administrator_and_a_role_less_caller_add_nothing(scene: Scene) -> None:
    before = note_rows(scene.crm.pg)
    for caller in (scene.admin, scene.role_less):
        for refused in (
            add_to_visit(caller, scene.planned, text("admin")),
            add_to_customer(caller, scene.customer_a, text("admin")),
            add_to_visit(caller, NOWHERE, text("admin")),
        ):
            assert refused.status_code == 403
    assert note_rows(scene.crm.pg) == before


@pytest.mark.parametrize(
    "field",
    ["author", "author_subject", "customer_id", "visit_id", "by_manager", "created_at", "id"],
)
def test_k01_edge_a_body_naming_more_than_the_text_is_refused(scene: Scene, field: str) -> None:
    values = {
        "author": REP_B,
        "author_subject": REP_B,
        "customer_id": scene.customer_b,
        "visit_id": scene.visit_b,
        "by_manager": True,
        "created_at": "2026-01-01T00:00:00Z",
        "id": NOWHERE,
    }
    body = {**text("pole"), field: values[field]}
    for refused in (
        add_to_visit(scene.rep_a, scene.planned, body),
        add_to_customer(scene.rep_a, scene.customer_a, body),
        add_to_customer(scene.manager, scene.customer_a, body),
    ):
        assert refused.status_code == 422, field
    assert note_count(scene.crm.pg) == 0


def test_k01_edge_an_identifier_that_is_not_a_uuid_is_refused(scene: Scene) -> None:
    for path in ("/api/visits/12/notes", "/api/customers/nie-uuid/notes"):
        assert scene.rep_a.send("POST", path, json=text("zly")).status_code == 422
    assert note_count(scene.crm.pg) == 0


def test_k01_edge_two_identical_notes_are_two_notes(scene: Scene) -> None:
    first = added_id(add_to_visit(scene.rep_a, scene.planned, text("ta sama")))
    second = added_id(add_to_visit(scene.rep_a, scene.planned, text("ta sama")))
    assert first != second
    assert sorted(listed_ids(visit_notes(scene.rep_a, scene.planned))) == sorted([first, second])


def test_k01_edge_a_visit_lists_only_its_own_notes(scene: Scene) -> None:
    added_id(add_to_visit(scene.rep_a, scene.planned, text("pierwsza wizyta")))
    assert listed(visit_notes(scene.rep_a, scene.moved)) == []


def test_k01_edge_an_archived_own_customer_and_its_visit_accept_a_note(scene: Scene) -> None:
    archived = customer(scene.rep_a, "Gospodarstwo K01 archiwum")
    visit_id = planned_id(
        scene.rep_a, visit_body(archived, (LATER_DAY, "14:00"), (LATER_DAY, "15:00"))
    )
    assert archive(scene.rep_a, archived).status_code == 200
    on_visit = added(add_to_visit(scene.rep_a, visit_id, text("archiwum wizyta")))
    on_customer = added(add_to_customer(scene.rep_a, archived, text("archiwum klient")))
    assert (on_visit["customer_id"], on_customer["customer_id"]) == (archived, archived)


def test_k01_edge_an_author_without_a_name_still_writes_and_shows_no_name(scene: Scene) -> None:
    set_display_name(scene.crm.pg, REP_A, None)
    unnamed = added(add_to_customer(scene.rep_a, scene.customer_a, text("bez nazwy")))
    assert unnamed["author_name"] is None
    drop_display_name_copy(scene.crm.pg, REP_A)
    no_copy = added(add_to_visit(scene.rep_a, scene.planned, text("bez kopii")))
    assert no_copy["author_name"] is None
    assert note_count(scene.crm.pg) == 2
    for note in listed(customer_notes(scene.manager, scene.customer_a)):
        assert note["author_name"] is None
