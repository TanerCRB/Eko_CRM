"""EKO-5-02 K-03 (VIS-3, PRH-1; ADR-0006 *Event content*, *Logging*, *Jobs carry identifiers only*;
ADR-0005 *What may appear in logs*): no request to Google ever carries an attendee, sends guest
notifications, or carries a value outside the ADR-0006 list, and no customer value reaches a log
line, a job row, or a URL or query string.

Planted markers go into every customer value the event may not carry and, for the log check, into
the name, address and phone it does carry; the double's error answers carry a marker in their
message too. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value
is synthetic.
"""

import logging
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko404.conftest import body as action_body
from tests.runtime.eko404.conftest import create as create_action
from tests.runtime.eko404.conftest import created_id, own_note, visit_note
from tests.runtime.eko501.conftest import rows_of
from tests.runtime.eko502.conftest import (
    Mirror,
    archive,
    cancel,
    customer_body,
    edit,
    edit_customer,
    make_customer,
    plan,
)
from tests.support import google_double as gd
from tests.support.eko302_nip import valid_nip

pytestmark = pytest.mark.runtime

GRANT = "rt-k03-rep-a"
MARK = "mk3x502"
NAME = f"Ferma {MARK}name"
STREET = f"ul. {MARK}street 3"
TOWN = f"{MARK}town"
PHONE = "+48555000502"
NIP = valid_nip(50203)
NEVER_SENT = {
    "email": f"{MARK}mail@example.invalid",
    "phone-note": f"{MARK}phonenote",
    "second-phone": "+48555000999",
    "note": f"{MARK}notetext",
    "action": f"{MARK}actiontext",
    "foreign-tax-id": f"{MARK.upper()}FOREIGN",
    "nip": NIP,
}
ERROR_TEXT = f"google-says-{MARK}"


def write_without_send_updates(requests: list[gd.CalendarRequest]) -> list[str]:
    return [
        f"{r.method} {r.path}"
        for r in requests
        if r.method != "GET" and r.params.get("sendUpdates") != ["none"]
    ]


def with_attendee(requests: list[gd.CalendarRequest]) -> list[str]:
    return [
        f"{r.method} {r.path}"
        for r in requests
        if isinstance(r.body, dict) and "attendees" in r.body
    ]


def planted(path: str, body: Any, params: dict[str, list[str]]) -> gd.CalendarRequest:
    return gd.CalendarRequest("POST", "insert", path, "", params, {}, "", body, None)


def test_eko502_k03_capture_self_test_catches_a_planted_request() -> None:
    assert write_without_send_updates([planted("/e", {}, {})]) == ["POST /e"]
    assert with_attendee([planted("/e", {"attendees": [{"email": "x"}]}, {})]) == ["POST /e"]
    assert write_without_send_updates([planted("/e", {}, {"sendUpdates": ["none"]})]) == []


def every_path(mirror: Mirror) -> Any:
    """Plan, edit, a failed attempt and its retry, a rejected one, cancel and archive; with the
    never-sent values all present in the database."""
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.double.error_description = ERROR_TEXT
    contacts = [
        {"kind": "phone", "value": PHONE, "primary": True, "note": NEVER_SENT["phone-note"]},
        {"kind": "phone", "value": NEVER_SENT["second-phone"]},
        {"kind": "email", "value": NEVER_SENT["email"]},
    ]
    customer_id = make_customer(rep, NAME, street=STREET, town=TOWN, tax_id=NIP, contacts=contacts)
    foreign = make_customer(rep, f"Hof {MARK}", country="DE", tax_id=NEVER_SENT["foreign-tax-id"])
    first = plan(rep, customer_id)
    note_id = own_note(rep, customer_id, NEVER_SENT["note"])
    visit_note(rep, first, NEVER_SENT["note"])
    created_id(create_action(rep, action_body(note_id, NEVER_SENT["action"])))
    mirror.calendar.script["insert"] = [gd.SERVER_ERROR]
    mirror.run()
    mirror.clock.advance(seconds=30)
    mirror.run()
    edit(rep, first, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.calendar.script["patch"] = [gd.BAD_REQUEST]
    mirror.run()
    edit(rep, first, start=("2026-11-30", "13:00"), end=("2026-11-30", "14:00"))
    edit_customer(rep, customer_id, customer_body(NAME, street=STREET, town=TOWN, tax_id=NIP,
                                                  contacts=contacts))  # fmt: skip
    mirror.run()
    second = plan(rep, customer_id, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    plan(rep, foreign)
    mirror.run()
    cancel(rep, second)
    mirror.calendar.script["delete"] = [gd.RATE_LIMIT]
    mirror.run()
    mirror.clock.advance(minutes=1)
    mirror.run()
    archive(rep, customer_id)
    mirror.run()
    return rep, customer_id


def test_eko502_k03_every_write_has_send_updates_none(mirror: Mirror) -> None:
    every_path(mirror)
    requests = mirror.calendar.all()
    assert {r.operation for r in requests} >= {"insert", "get", "patch", "delete"}
    assert write_without_send_updates(requests) == []


def test_eko502_k03_no_attendee_ever(mirror: Mirror) -> None:
    every_path(mirror)
    requests = mirror.calendar.all()
    assert requests
    assert with_attendee(requests) == []
    assert all("attendee" not in r.raw.lower() for r in requests)


def test_eko502_k03_never_sent_values_absent_from_every_request(mirror: Mirror) -> None:
    rep, customer_id = every_path(mirror)
    wire = "\n".join(r.wire() for r in mirror.calendar.all())
    for label, value in NEVER_SENT.items():
        assert value not in wire, label
    for word in ("planned", 'cancelled"', "moved", "unsynchronised"):
        assert word not in wire, word
    # Contrast: the values the event carries did cross, and the planted ones are stored.
    assert NAME in wire and PHONE in wire
    answer = rep.send("GET", f"/api/customers/{customer_id}").text
    assert NEVER_SENT["email"] in answer and NIP in answer


def test_eko502_k03_no_customer_value_in_logs_jobs_or_urls(
    mirror: Mirror, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    every_logger_at_debug(caplog)
    caplog.set_level(logging.DEBUG, logger="httpx")
    caplog.set_level(logging.DEBUG, logger="httpcore")
    job_rows: list[str] = []
    original_run = mirror.run

    def run_and_dump(provider: Any = None) -> float | None:
        job_rows.extend(rows_of(mirror.pg, "background_job"))
        return original_run(provider)

    # The pass is wrapped to dump the job rows before each run.
    monkeypatch.setattr(mirror, "run", run_and_dump)
    every_path(mirror)
    formatter = logging.Formatter("%(name)s %(levelname)s %(message)s")
    logged = "\n".join(formatter.format(r) + " " + repr(vars(r)) for r in caplog.records)
    stored = "\n".join(
        job_rows + rows_of(mirror.pg, "calendar_event") + rows_of(mirror.pg, "visit_calendar_sync")
    )
    urls = "\n".join(f"{r.path}?{r.query}" for r in mirror.calendar.all())
    values = (NAME, STREET, TOWN, PHONE, MARK, ERROR_TEXT, *NEVER_SENT.values())
    for value in values:
        assert value not in logged, value
        assert value not in stored, value
        assert value not in urls, value
    # Contrast: the capture is live, the jobs were dumped, and the name and phone did cross.
    assert any(r.name.startswith("app.") for r in caplog.records)
    assert job_rows
    bodies = "\n".join(r.raw for r in mirror.calendar.all())
    assert NAME in bodies and PHONE in bodies and STREET in bodies
