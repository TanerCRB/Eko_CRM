"""EKO-4-03 K-03 (ACC-5, PRH-6, NOT-1; ADR-0003-C46; gate 1 Q-B A): only a note's author edits it,
and an edit changes only its text. Authorship decides, not role: a caller that can read the note
but did not write it is told 403 `not permitted`; one outside the note's scope gets the answer for
a note that exists nowhere. Runtime, on real PostgreSQL and the OIDC stub; every value is
synthetic.
"""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko305.conftest import archive
from tests.runtime.eko401.conftest import NOT_PERMITTED, answer, customer, planned_id, visit_body
from tests.runtime.eko402.conftest import cancel, ok
from tests.runtime.eko403.conftest import (
    NOWHERE,
    add_to_customer,
    add_to_visit,
    added,
    customer_notes,
    edit_note,
    listed,
    note_rows,
    raw_note_row,
    set_display_name,
)

pytestmark = pytest.mark.runtime

START = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
DAY = "2026-12-03"
UNCHANGED = ("id", "customer_id", "visit_id", "author_subject", "by_manager", "created_at")


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(START)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        set_display_name(crm.pg, REP_A, "Anna K03")
        self.customer_a = customer(self.rep_a, "Gospodarstwo K03 A")
        self.visit_a = planned_id(
            self.rep_a, visit_body(self.customer_a, (DAY, "10:00"), (DAY, "11:00"))
        )
        self.customer_both = customer(self.both, "Gospodarstwo K03 obie")
        self.visit_note = self.note(add_to_visit(self.rep_a, self.visit_a, {"text": "Wizyta A"}))
        self.customer_note = self.note(
            add_to_customer(self.rep_a, self.customer_a, {"text": "Klient A"})
        )
        self.manager_note = self.note(
            add_to_customer(self.manager, self.customer_a, {"text": "Kierownik"})
        )
        self.both_note = self.note(
            add_to_customer(self.both, self.customer_both, {"text": "Obie role"})
        )
        # Later edits happen at another instant: an edit must not take the creation instant.
        self.clock.advance(hours=3)

    def note(self, response: Any) -> str:
        identifier: str = added(response)["id"]
        return identifier

    def row(self, note_id: str) -> dict[str, Any]:
        loaded: dict[str, Any] = json.loads(raw_note_row(self.crm.pg, note_id))
        return loaded

    def others(self, note_id: str) -> list[str]:
        return [r for r in note_rows(self.crm.pg) if note_id not in r]


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def edited(scene: Scene, browser: Browser, note_id: str, text: str) -> dict[str, Any]:
    before, others = scene.row(note_id), scene.others(note_id)
    shown = ok(edit_note(browser, note_id, {"text": text}))
    after = scene.row(note_id)
    assert after["text"] == text
    assert {k: after[k] for k in UNCHANGED} == {k: before[k] for k in UNCHANGED}
    assert scene.others(note_id) == others
    return shown


def test_k03_each_author_edits_its_own_note_and_only_the_text_changes(scene: Scene) -> None:
    for browser, note_id in (
        (scene.rep_a, scene.visit_note),
        (scene.rep_a, scene.customer_note),
        (scene.manager, scene.manager_note),
        (scene.both, scene.both_note),
    ):
        before = scene.row(note_id)
        shown = edited(scene, browser, note_id, f"Poprawione {note_id[:8]}")
        assert shown["text"] == f"Poprawione {note_id[:8]}"
        assert shown["id"] == note_id
        assert shown["authored_by_caller"] is True
        assert datetime.fromisoformat(shown["created_at"]) == datetime.fromisoformat(
            before["created_at"]
        )
    later = {n["id"]: n["text"] for n in listed(customer_notes(scene.rep_a, scene.customer_a))}
    assert later[scene.visit_note] == f"Poprawione {scene.visit_note[:8]}"


def test_k03_contrast_a_reader_that_did_not_write_the_note_is_not_permitted(
    scene: Scene,
) -> None:
    for browser, note_id in (
        (scene.manager, scene.visit_note),
        (scene.manager, scene.customer_note),
        (scene.both, scene.customer_note),
        (scene.rep_a, scene.manager_note),
    ):
        before = note_rows(scene.crm.pg)
        refused = edit_note(browser, note_id, {"text": "Cudza zmiana"})
        assert (refused.status_code, refused.json()) == NOT_PERMITTED
        assert note_rows(scene.crm.pg) == before
    # The same edits by each note's author succeed.
    edited(scene, scene.rep_a, scene.customer_note, "Autor A")
    edited(scene, scene.manager, scene.manager_note, "Autor kierownik")


def test_k03_contrast_rep_b_editing_a_rep_a_note_is_answered_as_nowhere(scene: Scene) -> None:
    before = note_rows(scene.crm.pg)
    for note_id in (scene.visit_note, scene.customer_note, scene.manager_note):
        refused = edit_note(scene.rep_b, note_id, {"text": "Obca zmiana"})
        assert refused.status_code == 404
        assert answer(refused) == answer(edit_note(scene.rep_b, NOWHERE, {"text": "Obca zmiana"}))
    assert note_rows(scene.crm.pg) == before


@pytest.mark.parametrize(
    "field",
    ["author", "author_subject", "customer_id", "visit_id", "by_manager", "created_at", "id"],
)
def test_k03_edge_an_edit_body_naming_more_than_the_text_changes_nothing(
    scene: Scene, field: str
) -> None:
    values: dict[str, Any] = {
        "author": REP_B,
        "author_subject": REP_B,
        "customer_id": scene.customer_both,
        "visit_id": NOWHERE,
        "by_manager": True,
        "created_at": "2026-01-01T00:00:00Z",
        "id": NOWHERE,
    }
    before = note_rows(scene.crm.pg)
    refused = edit_note(scene.rep_a, scene.visit_note, {"text": "Nowe", field: values[field]})
    assert refused.status_code == 422
    assert note_rows(scene.crm.pg) == before


def test_k03_edge_an_edit_to_the_same_text_changes_nothing(scene: Scene) -> None:
    before = note_rows(scene.crm.pg)
    assert ok(edit_note(scene.rep_a, scene.visit_note, {"text": "Wizyta A"}))["text"] == "Wizyta A"
    assert note_rows(scene.crm.pg) == before


def test_k03_edge_the_author_edits_on_a_cancelled_visit_and_an_archived_customer(
    scene: Scene,
) -> None:
    ok(cancel(scene.rep_a, scene.visit_a))
    edited(scene, scene.rep_a, scene.visit_note, "Po odwołaniu")
    assert archive(scene.rep_a, scene.customer_a).status_code == 200
    edited(scene, scene.rep_a, scene.customer_note, "Po archiwizacji")


def test_k03_edge_an_author_that_lost_manager_still_edits_its_own_note(scene: Scene) -> None:
    rep_only_now = scene.crm.login(REP_AND_MANAGER, ["rep"])
    shown = edited(scene, rep_only_now, scene.both_note, "Bez roli kierownika")
    # The mark is of the moment of writing, never recomputed by an edit.
    assert shown["by_manager"] is True
