"""EKO-5-02 K-02 (VIS-3; ADR-0006 *Event content*, *What is read back*; Q-2 A): an event carries
exactly the ADR-0006 *Event content* fields with the decided values and no other field, and a
value cleared in the app is cleared in Google. Checked at the double's HTTP capture: visibility,
attendees and the notification setting are the adapter's own constants, which no assertion on a
fake provider could see. Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double;
every value is synthetic.
"""

import unicodedata
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    ENVIRONMENT,
    PHONE,
    Mirror,
    body_of,
    customer_body,
    edit,
    edit_customer,
    make_customer,
    plan,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-k02-rep-a"
BODY_KEYS = {
    "id", "summary", "location", "description", "start", "end", "extendedProperties",
    "visibility",
}  # fmt: skip
READ_BACK_FIELDS = {"id", "status", "start", "end", "updated", "etag", "extendedProperties/private"}


def linked_rep(mirror: Mirror) -> Any:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    return rep


def insert_body(mirror: Mirror) -> dict[str, Any]:
    [insert] = mirror.calendar.all("insert")
    assert isinstance(insert.body, dict)
    return insert.body


def test_eko502_k02_event_fields_are_exactly_the_list(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    customer_id = make_customer(
        rep,
        voivodeship="zachodniopomorskie",
        county="kołobrzeski",
        contacts=[
            {"kind": "phone", "value": PHONE, "primary": True, "note": "notatka-telefonu-k02"},
            {"kind": "phone", "value": "+48600999888"},
            {"kind": "email", "value": "k02@example.invalid"},
        ],
    )
    visit_id = plan(rep, customer_id)
    mirror.run()

    sent = insert_body(mirror)
    assert set(sent) == BODY_KEYS
    assert set(sent["extendedProperties"]) == {"private"}
    assert f"{ENVIRONMENT}:{visit_id}" in sent["extendedProperties"]["private"].values()
    assert sent["summary"] == "Wizyta: Gospodarstwo Testowe 502"
    assert sent["location"] == "ul. Polna 5, 00-950 Testowo, PL"
    assert sent["description"] == PHONE
    assert sent["start"] == {"dateTime": "2026-11-30T10:00:00+01:00", "timeZone": "Europe/Warsaw"}
    assert sent["end"] == {"dateTime": "2026-11-30T11:00:00+01:00", "timeZone": "Europe/Warsaw"}
    assert sent["visibility"] == "private"
    raw = mirror.calendar.all("insert")[0].raw
    # Contrast: the voivodeship, county, phone note and other contacts are stored, not sent.
    for absent in ("zachodniopomorskie", "kołobrzeski", "notatka-telefonu-k02", "+48600999888",
                   "k02@example.invalid"):  # fmt: skip
        assert absent not in raw, absent


def test_eko502_k02_location_and_description_fall_back(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    with_address = make_customer(rep)
    plan(rep, with_address, own_address="Pole przy drodze 7")
    bare = make_customer(
        rep, "Gospodarstwo Bez Adresu", street=None, postal_code=None, town=None, contacts=[]
    )
    plan(rep, bare)
    email_primary = make_customer(
        rep,
        "Gospodarstwo Mailowe",
        contacts=[{"kind": "email", "value": "k02b@example.invalid", "primary": True},
                  {"kind": "phone", "value": PHONE}],
    )  # fmt: skip
    plan(rep, email_primary)
    country_only = make_customer(
        rep, "Hof Ohne Adresse", country="DE", street=None, postal_code=None, town=None
    )
    plan(rep, country_only)
    mirror.run()

    sent = {r.body["summary"]: r.body for r in mirror.calendar.all("insert")}
    assert sent["Wizyta: Gospodarstwo Testowe 502"]["location"] == "Pole przy drodze 7"
    assert "location" not in sent["Wizyta: Gospodarstwo Bez Adresu"]
    assert sent["Wizyta: Gospodarstwo Bez Adresu"]["description"] == ""
    assert sent["Wizyta: Gospodarstwo Mailowe"]["description"] == ""
    assert sent["Wizyta: Gospodarstwo Mailowe"]["location"] == "ul. Polna 5, 00-950 Testowo, PL"
    assert "location" not in sent["Wizyta: Hof Ohne Adresse"]


def test_eko502_k02_cleared_values_are_cleared_in_google(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    customer_id = make_customer(rep, street=None, postal_code=None, town=None)
    visit_id = plan(rep, customer_id, own_address="Pole przy drodze 7")
    mirror.run()
    assert body_of(mirror, GRANT, visit_id)["location"] == "Pole przy drodze 7"
    assert body_of(mirror, GRANT, visit_id)["description"] == PHONE

    edit(rep, visit_id)  # own address omitted: none
    mirror.run()
    assert "location" not in body_of(mirror, GRANT, visit_id)

    edit_customer(rep, customer_id, customer_body(street=None, postal_code=None, town=None,
                                                  contacts=[]))  # fmt: skip
    mirror.run()
    assert body_of(mirror, GRANT, visit_id)["description"] == ""

    # Contrast: setting a primary phone fills the description again.
    edit_customer(rep, customer_id, customer_body(street=None, postal_code=None, town=None))
    mirror.run()
    assert body_of(mirror, GRANT, visit_id)["description"] == PHONE
    # A primary e-mail empties it.
    edit_customer(
        rep,
        customer_id,
        customer_body(street=None, postal_code=None, town=None,
                      contacts=[{"kind": "email", "value": "k02c@example.invalid",
                                 "primary": True}]),
    )  # fmt: skip
    mirror.run()
    assert body_of(mirror, GRANT, visit_id)["description"] == ""


def test_eko502_k02_reads_ask_only_for_listed_fields(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    visit_id = plan(rep, make_customer(rep))
    mirror.run()
    edit(rep, visit_id, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    mirror.run()
    requests = mirror.calendar.all()
    assert {r.operation for r in requests} >= {"insert", "get", "patch"}
    for request in requests:
        if request.operation == "delete":
            continue
        [fields] = request.params["fields"]
        assert set(fields.split(",")) == READ_BACK_FIELDS, request.operation


def test_eko502_k02_text_edges_are_sent_as_stored(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    name = unicodedata.normalize("NFC", "Zażółć <b>gęślą</b> <script>jaźń</script>")
    customer_id = make_customer(rep, name)
    long_address = "A" * 200
    plan(rep, customer_id, own_address=long_address)
    mirror.run()
    sent = insert_body(mirror)
    assert sent["summary"].encode("utf-8") == f"Wizyta: {name}".encode()
    assert sent["location"] == long_address


def test_eko502_k02_dst_and_midnight_are_sent_as_the_stored_instants(mirror: Mirror) -> None:
    rep = linked_rep(mirror)
    customer_id = make_customer(rep)
    plan(rep, customer_id, start=("2027-03-28", "01:30"), end=("2027-03-28", "03:30"))
    plan(rep, customer_id, start=("2026-12-05", "23:00"), end=("2026-12-06", "01:00"))
    mirror.run()
    sent = sorted((r.body["start"]["dateTime"], r.body["end"]["dateTime"])
                  for r in mirror.calendar.all("insert"))  # fmt: skip
    assert sent == [
        ("2026-12-05T23:00:00+01:00", "2026-12-06T01:00:00+01:00"),
        ("2027-03-28T01:30:00+01:00", "2027-03-28T03:30:00+02:00"),
    ]
