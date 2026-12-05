"""EKO-4-03 K-02 (ACC-4, ACC-5, PRH-4; ADR-0003-C45, ADR-0005-C25; gate 1 G-8, G-10, Q-A, Q-D,
Q-E, Q-F A): a rep reads every note of its own customers, of every author, and nothing of another
rep's; the manager reads every note; a note's visibility is decided by its customer's owner, never
by its author or its visit's owner. A note answer shows its author's name only to a caller whose
scope holds the note, says whether the caller authored it, and carries no staff subject and no
visit value but the visit's identifier. Since EKO-3-07 (ADR-0003-C45 as restated, G-7 A) a rep
also reads a note it authored on a visit it owns, and writes it only on its own customer (G-10 A).

A visit of rep A on a customer rep B owns, with rep A's note on it, is planted through SQL: it
separates a note's customer owner from its visit's owner and its author. Runtime, on
real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import unicodedata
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
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko401.conftest import answer, customer, planned_id, plant_visit, visit_body
from tests.runtime.eko402.conftest import cancel, ok
from tests.runtime.eko403.conftest import (
    NOTE_KEYS,
    NOWHERE,
    add_to_customer,
    add_to_visit,
    added_id,
    customer_notes,
    edit_note,
    listed,
    listed_ids,
    plant_note,
    set_display_name,
    visit_notes,
)
from tests.support import log_lines as ll

pytestmark = pytest.mark.runtime

START = datetime(2026, 11, 20, 8, 0, tzinfo=UTC)
DAY = "2026-12-03"
TOKEN = "k02n403"
TEXT_A = f"Uwagi-{TOKEN}-ąę <b>A</b>"
TEXT_B = f"Uwagi-{TOKEN}-B"
NAME_MARKERS = {
    REP_A: f"Żaneta-{TOKEN}-Ą",
    MANAGER: f"Łucja-{TOKEN}-Kierownik",
    REP_AND_MANAGER: f"Ćwikła-{TOKEN}-Obie",
}
SUBJECTS = (REP_A, REP_B, MANAGER, REP_AND_MANAGER, ADMINISTRATOR, ROLE_LESS)


def forms(value: str) -> list[str]:
    return sorted({unicodedata.normalize("NFC", value), unicodedata.normalize("NFD", value)})


A_FORMS = [f for marker in NAME_MARKERS.values() for f in forms(marker)] + forms(TEXT_A)


class Scene:
    """Rep A's customer with rep A's visit notes, a customer-level note, a manager note and a
    `rep`+`manager` note; rep B's customer with rep B's notes; each note made one minute after the
    one before, so the order newest first is observable. With `planted`, a visit of rep A on rep
    B's customer carrying a rep A note."""

    def __init__(self, crm: Crm, planted: bool = False) -> None:
        self.crm = crm
        self.clock = FakeClock(START)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        self.role_less = crm.login(ROLE_LESS, [])
        for subject, name in NAME_MARKERS.items():
            set_display_name(crm.pg, subject, name)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K02 A")
        self.visit_a = planned_id(
            self.rep_a, visit_body(self.customer_a, (DAY, "10:00"), (DAY, "11:00"))
        )
        self.visit_a2 = planned_id(
            self.rep_a, visit_body(self.customer_a, (DAY, "12:00"), (DAY, "13:00"))
        )
        self.empty_visit = planned_id(
            self.rep_a, visit_body(self.customer_a, (DAY, "14:00"), (DAY, "15:00"))
        )
        self.customer_b = customer(self.rep_b, "Gospodarstwo K02 B")
        self.visit_b = planned_id(
            self.rep_b, visit_body(self.customer_b, (DAY, "10:00"), (DAY, "11:00"))
        )
        self.empty_customer = customer(self.rep_a, "Gospodarstwo K02 puste")
        self.a_visit_notes = [self.note(add_to_visit, self.rep_a, self.visit_a) for _ in range(2)]
        self.a_visit2_note = self.note(add_to_visit, self.rep_a, self.visit_a2)
        self.a_customer_note = self.note(add_to_customer, self.rep_a, self.customer_a)
        self.manager_note = self.note(add_to_customer, self.manager, self.customer_a)
        self.both_note = self.note(add_to_customer, self.both, self.customer_a)
        self.b_notes = [
            self.note(add_to_visit, self.rep_b, self.visit_b, TEXT_B),
            self.note(add_to_customer, self.rep_b, self.customer_b, TEXT_B),
        ]
        self.planted_visit: str | None = None
        self.planted_note: str | None = None
        if planted:
            self.planted_visit = plant_visit(
                crm.pg,
                REP_A,
                self.customer_b,
                datetime(2026, 12, 3, 9, 0, tzinfo=UTC),
                datetime(2026, 12, 3, 10, 0, tzinfo=UTC),
            )
            # Planted: since EKO-3-07 rep A may not write a note on a visit of rep B's customer.
            self.clock.advance(minutes=1)
            self.planted_note = plant_note(
                crm.pg, REP_A, self.customer_b, TEXT_A, self.planted_visit
            )

    def note(self, add: Any, browser: Browser, parent: str, text: str = TEXT_A) -> str:
        self.clock.advance(minutes=1)
        return added_id(add(browser, parent, {"text": text}))

    @property
    def a_customer_notes(self) -> list[str]:
        """Every note on rep A's customer, newest first."""
        return [
            self.both_note,
            self.manager_note,
            self.a_customer_note,
            self.a_visit2_note,
            *reversed(self.a_visit_notes),
        ]


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def test_k02_a_rep_lists_every_note_of_its_customer_of_every_author_newest_first(
    scene: Scene,
) -> None:
    notes = listed(customer_notes(scene.rep_a, scene.customer_a))
    assert [n["id"] for n in notes] == scene.a_customer_notes
    by_id = {n["id"]: n for n in notes}
    for note_id in scene.a_customer_notes:
        assert sorted(by_id[note_id]) == NOTE_KEYS
        assert by_id[note_id]["customer_id"] == scene.customer_a
    assert by_id[scene.manager_note]["author_name"] == NAME_MARKERS[MANAGER]
    assert by_id[scene.both_note]["author_name"] == NAME_MARKERS[REP_AND_MANAGER]
    assert by_id[scene.a_customer_note]["author_name"] == NAME_MARKERS[REP_A]
    assert (by_id[scene.manager_note]["by_manager"], by_id[scene.both_note]["by_manager"]) == (
        True,
        True,
    )
    assert by_id[scene.a_visit_notes[0]]["visit_id"] == scene.visit_a
    assert by_id[scene.a_customer_note]["visit_id"] is None
    assert listed_ids(visit_notes(scene.rep_a, scene.visit_a)) == list(
        reversed(scene.a_visit_notes)
    )


def test_k02_the_authored_by_caller_flag_follows_the_caller(scene: Scene) -> None:
    as_rep = {
        n["id"]: n["authored_by_caller"]
        for n in listed(customer_notes(scene.rep_a, scene.customer_a))
    }
    assert as_rep == {
        **dict.fromkeys(scene.a_customer_notes, True),
        scene.manager_note: False,
        scene.both_note: False,
    }
    as_manager = {
        n["id"]: n["authored_by_caller"]
        for n in listed(customer_notes(scene.manager, scene.customer_a))
    }
    assert as_manager == {**dict.fromkeys(scene.a_customer_notes, False), scene.manager_note: True}
    as_both = {
        n["id"]: n["authored_by_caller"]
        for n in listed(customer_notes(scene.both, scene.customer_a))
    }
    assert as_both == {**dict.fromkeys(scene.a_customer_notes, False), scene.both_note: True}


def test_k02_the_manager_reads_every_note_of_every_customer(scene: Scene) -> None:
    assert listed_ids(customer_notes(scene.manager, scene.customer_a)) == scene.a_customer_notes
    assert listed_ids(customer_notes(scene.manager, scene.customer_b)) == list(
        reversed(scene.b_notes)
    )
    assert listed_ids(visit_notes(scene.manager, scene.visit_a)) == list(
        reversed(scene.a_visit_notes)
    )
    assert listed_ids(visit_notes(scene.manager, scene.visit_b)) == [scene.b_notes[0]]


def test_k02_contrast_rep_b_reading_rep_a_notes_is_answered_as_nowhere(scene: Scene) -> None:
    assert answer(customer_notes(scene.rep_b, scene.customer_a)) == answer(
        customer_notes(scene.rep_b, NOWHERE)
    )
    assert customer_notes(scene.rep_b, scene.customer_a).status_code == 404
    assert answer(visit_notes(scene.rep_b, scene.visit_a)) == answer(
        visit_notes(scene.rep_b, NOWHERE)
    )
    edit = edit_note(scene.rep_b, scene.a_customer_note, {"text": "obcy"})
    assert answer(edit) == answer(edit_note(scene.rep_b, NOWHERE, {"text": "obcy"}))


def test_k02_a_note_answer_carries_no_staff_subject_and_no_visit_value(scene: Scene) -> None:
    for browser in (scene.rep_a, scene.manager, scene.both):
        for response in (
            customer_notes(browser, scene.customer_a),
            visit_notes(browser, scene.visit_a),
            customer_notes(scene.manager, scene.customer_b),
        ):
            for note in listed(response):
                assert sorted(note) == NOTE_KEYS
            for subject in SUBJECTS:
                assert subject not in response.text


def test_k02_a_name_marker_appears_only_as_its_notes_author_name(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    every_logger_at_debug(caplog)
    as_b = [
        customer_notes(scene.rep_b, scene.customer_a),
        visit_notes(scene.rep_b, scene.visit_a),
        visit_notes(scene.rep_b, scene.visit_a2),
        customer_notes(scene.rep_b, scene.customer_b),
        visit_notes(scene.rep_b, scene.visit_b),
        edit_note(scene.rep_b, scene.manager_note, {"text": "obcy"}),
        edit_note(scene.rep_b, scene.a_visit_notes[0], {"text": "obcy"}),
    ]
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    assert ll.leaks(logged_text(caplog.records), *A_FORMS) == []
    for response in as_b:
        for form in A_FORMS:
            assert form not in response.text
            assert form not in str(response.headers)
            assert form not in str(response.request.url)
    # Contrast: the same reads by the manager show those names as the authors' names.
    names = {n["author_name"] for n in listed(customer_notes(scene.manager, scene.customer_a))}
    assert set(NAME_MARKERS.values()) <= names
    for browser in (scene.rep_a, scene.manager, scene.both):
        response = customer_notes(browser, scene.customer_a)
        authors = [n["author_name"] for n in listed(response)]
        for marker in NAME_MARKERS.values():
            assert response.text.count(marker) == authors.count(marker)


def test_k02_planted_row_a_note_on_an_own_visit_is_read_by_its_author_and_the_customers_owner(
    crm: Crm,
) -> None:
    scene = Scene(crm, planted=True)
    assert scene.planted_visit is not None and scene.planted_note is not None
    # Rep A reads its own planted visit (C42) and its own note on it (C45 restated, G-7 A), but not
    # rep B's customer, whose note list stays the missing answer.
    assert ok(scene.rep_a.send("GET", f"/api/visits/{scene.planted_visit}"))["id"]
    assert listed_ids(visit_notes(scene.rep_a, scene.planted_visit)) == [scene.planted_note]
    assert scene.planted_note not in listed_ids(customer_notes(scene.rep_a, scene.customer_a))
    assert customer_notes(scene.rep_a, scene.customer_b).status_code == 404
    # Rep B, the customer's owner, lists it with its author's name (ADR-0005-C25).
    b_lists = {n["id"]: n for n in listed(customer_notes(scene.rep_b, scene.customer_b))}
    assert scene.planted_note in b_lists
    assert b_lists[scene.planted_note]["author_name"] == NAME_MARKERS[REP_A]
    assert b_lists[scene.planted_note]["visit_id"] == scene.planted_visit
    # Rep B reads the visit through its customer (C42 restated, G-11 A), and so its note list.
    assert listed_ids(visit_notes(scene.rep_b, scene.planted_visit)) == [scene.planted_note]
    assert scene.planted_note in listed_ids(customer_notes(scene.manager, scene.customer_b))
    # The author reads the note but may not write it on a customer it does not own (G-10 A).
    refused = edit_note(scene.rep_a, scene.planted_note, {"text": "zmiana"})
    assert (refused.status_code, refused.json()) == (403, {"detail": "not permitted"})


def test_k02_edge_no_notes_is_an_empty_list_and_one_note_a_list_of_one(scene: Scene) -> None:
    assert listed(customer_notes(scene.rep_a, scene.empty_customer)) == []
    assert listed(visit_notes(scene.rep_a, scene.empty_visit)) == []
    assert listed_ids(visit_notes(scene.rep_a, scene.visit_a2)) == [scene.a_visit2_note]


def test_k02_edge_an_edited_note_keeps_its_place(scene: Scene) -> None:
    before = listed_ids(customer_notes(scene.rep_a, scene.customer_a))
    scene.clock.advance(hours=1)
    edited = edit_note(scene.rep_a, scene.a_visit_notes[0], {"text": "Poprawione"})
    assert edited.status_code == 200, edited.text
    assert listed_ids(customer_notes(scene.rep_a, scene.customer_a)) == before


def test_k02_edge_a_cancelled_visits_notes_are_listed(scene: Scene) -> None:
    ok(cancel(scene.rep_a, scene.visit_a))
    assert listed_ids(visit_notes(scene.rep_a, scene.visit_a)) == list(
        reversed(scene.a_visit_notes)
    )


def test_k02_edge_administrator_and_role_less_callers_read_nothing(scene: Scene) -> None:
    for browser in (scene.admin, scene.role_less):
        for response in (
            customer_notes(browser, scene.customer_a),
            visit_notes(browser, scene.visit_a),
            customer_notes(browser, NOWHERE),
        ):
            assert response.status_code == 403
            assert TEXT_A not in response.text


def test_k02_edge_rewriting_the_copys_rep_item_changes_no_note_answer(scene: Scene) -> None:
    def reads() -> list[httpx.Response]:
        return [
            customer_notes(scene.rep_a, scene.customer_a),
            customer_notes(scene.manager, scene.customer_a),
            visit_notes(scene.rep_a, scene.visit_a),
        ]

    before = [answer(r) for r in reads()]
    scene.crm.pg.rows(
        "UPDATE staff_display_name SET is_rep = NOT is_rep RETURNING subject",
    )
    assert [answer(r) for r in reads()] == before


def test_k02_names_are_shown_in_the_form_the_copy_holds(crm: Crm) -> None:
    scene = Scene(crm)
    nfd = unicodedata.normalize("NFD", NAME_MARKERS[MANAGER])
    set_display_name(crm.pg, MANAGER, nfd)
    [shown] = [
        n
        for n in listed(customer_notes(scene.rep_a, scene.customer_a))
        if n["id"] == scene.manager_note
    ]
    assert shown["author_name"] == nfd
