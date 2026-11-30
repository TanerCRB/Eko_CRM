"""EKO-4-03 K-04, runtime half (gate 1 G-3 A, G-9 A; ADR-0002 *Polish text*): through the API, on
create and on edit, a note's text is refused with 422 naming the text field, with a fixed reason
that repeats no value, when it is missing, `null`, empty, whitespace only, unstorable or over
10 000 characters of its stored form; nothing is stored on create and the note stays byte-equal on
edit. Otherwise it is stored trimmed and NFC with its inside unchanged, and answered as stored;
no markup is interpreted. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import json
import unicodedata
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import customer, planned_id, visit_body
from tests.runtime.eko402.conftest import ok
from tests.runtime.eko403.conftest import (
    add_to_customer,
    add_to_visit,
    added,
    edit_note,
    listed,
    note_count,
    note_rows,
    raw_note_row,
    visit_notes,
)

pytestmark = pytest.mark.runtime

LIMIT = 10_000
INSIDE = 'Uwaga: <script>alert(1)</script> &amp; zażółć gęślą jaźń \U0001f33e\n\r\n\tkoniec  "x"'
NFD_A = unicodedata.normalize("NFD", "ą")
# The raw bodies, as JSON text, so a lone surrogate travels as its escape.
REFUSED: dict[str, str] = {
    "missing": "{}",
    "null": '{"text": null}',
    "empty": '{"text": ""}',
    "space": '{"text": " "}',
    "tabs": '{"text": "\\t\\t"}',
    "newlines": '{"text": "\\n\\r\\n"}',
    "nbsp": '{"text": "\\u00a0"}',
    "ideographic-space": '{"text": "\\u3000 "}',
    "nul": '{"text": "x\\u0000y"}',
    "lone-surrogate": '{"text": "x\\ud800y"}',
    "10001": json.dumps({"text": "x" * (LIMIT + 1)}),
    "10001-nfc-of-nfd": json.dumps({"text": NFD_A * (LIMIT + 1)}),
    "over-the-raw-cap": json.dumps({"text": " " * (4 * LIMIT + 1)}),
}
ACCEPTED: dict[str, tuple[str, str]] = {
    "x": ("x", "x"),
    "padded": ("  x  ", "x"),
    "10000": ("x" * LIMIT, "x" * LIMIT),
    "inside": (INSIDE, INSIDE),
    "inside-padded": (f" 　{INSIDE}\n ", INSIDE),
    "nfd": (unicodedata.normalize("NFD", "Zażółć gęślą"), "Zażółć gęślą"),
    "nfd-longer-than-the-bound": (NFD_A * 6_000, "ą" * 6_000),
    "repeated-spaces": ("a     b", "a     b"),
}


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        crm.app.state.clock = FakeClock(datetime(2026, 11, 20, 8, 0, tzinfo=UTC))
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_a = customer(self.rep_a, "Gospodarstwo K04")
        self.visit_a = planned_id(
            self.rep_a,
            visit_body(self.customer_a, ("2026-12-03", "10:00"), ("2026-12-03", "11:00")),
        )

    def send(self, method: str, path: str, raw: str) -> httpx.Response:
        return self.rep_a.send(
            method, path, content=raw.encode("utf-8", "surrogatepass"),
            headers={"content-type": "application/json"},
        )  # fmt: skip


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


def assert_refused(response: httpx.Response, raw: str) -> None:
    assert response.status_code == 422, response.text[:300]
    errors: list[dict[str, Any]] = response.json()["detail"]
    assert [e["loc"] for e in errors] == [["body", "text"]]
    shown = response.text
    value = json.loads(raw).get("text") if "\\ud800" not in raw else None
    if isinstance(value, str) and value.strip():
        assert value[:50] not in shown


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_k04_a_refused_text_stores_nothing_on_create(scene: Scene, case: str) -> None:
    raw = REFUSED[case]
    for path in (f"/api/visits/{scene.visit_a}/notes", f"/api/customers/{scene.customer_a}/notes"):
        assert_refused(scene.send("POST", path, raw), raw)
    assert note_count(scene.crm.pg) == 0


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_k04_a_refused_text_leaves_the_note_byte_equal_on_edit(scene: Scene, case: str) -> None:
    note_id = added(add_to_visit(scene.rep_a, scene.visit_a, {"text": "Przed"}))["id"]
    before = note_rows(scene.crm.pg)
    raw = REFUSED[case]
    assert_refused(scene.send("PUT", f"/api/notes/{note_id}", raw), raw)
    assert note_rows(scene.crm.pg) == before


@pytest.mark.parametrize("case", sorted(ACCEPTED))
def test_k04_an_accepted_text_is_stored_trimmed_nfc_with_its_inside_unchanged(
    scene: Scene, case: str
) -> None:
    raw, stored = ACCEPTED[case]
    on_visit = added(add_to_visit(scene.rep_a, scene.visit_a, {"text": raw}))
    on_customer = added(add_to_customer(scene.rep_a, scene.customer_a, {"text": raw}))
    edited = ok(edit_note(scene.rep_a, on_customer["id"], {"text": raw}))
    for shown in (on_visit, on_customer, edited):
        assert shown["text"] == stored
        assert json.loads(raw_note_row(scene.crm.pg, shown["id"]))["text"] == stored
    [listed_note] = listed(visit_notes(scene.rep_a, scene.visit_a))
    assert listed_note["text"] == stored


def test_k04_contrast_one_character_apart_the_result_reverses(scene: Scene) -> None:
    assert add_to_customer(scene.rep_a, scene.customer_a, {"text": " "}).status_code == 422
    assert add_to_customer(scene.rep_a, scene.customer_a, {"text": "x"}).status_code == 201
    over = add_to_customer(scene.rep_a, scene.customer_a, {"text": "x" * (LIMIT + 1)})
    assert over.status_code == 422
    at = add_to_customer(scene.rep_a, scene.customer_a, {"text": "x" * LIMIT})
    assert at.status_code == 201
    assert note_count(scene.crm.pg) == 2


def test_k04_edge_a_body_over_the_request_limit_is_refused_with_nothing_stored(
    scene: Scene,
) -> None:
    raw = json.dumps({"text": "x" * (2 * 1024 * 1024 + 1)})
    refused = scene.send("POST", f"/api/customers/{scene.customer_a}/notes", raw)
    assert refused.status_code == 413
    assert note_count(scene.crm.pg) == 0
