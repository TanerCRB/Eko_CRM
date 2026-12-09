"""EKO-5-02 QA contrasts: scenarios narrowed so that each one is decided by a single mechanism.

- K-01 (M-EKO-5-02-06): the existing no-op test runs an identical visit edit and a NIP change
  together with a cancel, and only the repeated cancel is checked after a pass; the update an
  identical edit would wrongly queue is then answered "done" by the cancelled visit and sends
  nothing. Here each no-op change is alone, and its contrast changes exactly one held value.
- Schema (revision 0016): the event identifier is unique among event records, and a position is
  unique in one event record's queue. No behaviour test reaches either index, because identifiers
  are random and a record's queue is appended to under its lock; the database refusal is the only
  observable, shown next to the accepted contrast.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic.
"""

import uuid
from typing import Any

import psycopg
import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko502.conftest import (
    Mirror,
    customer_body,
    edit,
    edit_customer,
    jobs_of,
    make_customer,
    plan,
    record,
)
from tests.support.eko302_nip import valid_nip

pytestmark = pytest.mark.runtime

GRANT = "rt-qa502-rep-a"


def mirrored_visit(mirror: Mirror) -> tuple[Any, str, str]:
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    customer_id = make_customer(rep)
    visit_id = plan(rep, customer_id)
    mirror.run()
    found = record(mirror.pg, visit_id)
    assert found is not None and found["state"] == "confirmed"
    mirror.calendar.forget()
    return rep, customer_id, visit_id


def test_eko502_qa_k01_an_identical_visit_edit_alone_queues_and_sends_nothing(
    mirror: Mirror,
) -> None:
    rep, _, visit_id = mirrored_visit(mirror)

    edit(rep, visit_id)  # the whole visit exactly as it is stored

    assert jobs_of(mirror.pg, visit_id) == []
    mirror.run()
    assert mirror.calendar.all() == []

    # Contrast: the same edit with only the end moved queues one update and sends it.
    edit(rep, visit_id, end=("2026-11-30", "11:30"))
    assert [job["kind"] for job in jobs_of(mirror.pg, visit_id)] == ["update_event"]
    mirror.run()
    assert [r.operation for r in mirror.calendar.writes()] == ["patch"]


def test_eko502_qa_k01_a_nip_only_customer_edit_alone_queues_and_sends_nothing(
    mirror: Mirror,
) -> None:
    rep, customer_id, visit_id = mirrored_visit(mirror)

    edit_customer(rep, customer_id, customer_body(tax_id=valid_nip(504)))

    assert jobs_of(mirror.pg, visit_id) == []
    mirror.run()
    assert mirror.calendar.all() == []

    # Contrast: the same edit with the name changed too queues one update and sends it.
    edit_customer(rep, customer_id, customer_body("Gospodarstwo QA 502", tax_id=valid_nip(504)))
    assert [job["kind"] for job in jobs_of(mirror.pg, visit_id)] == ["update_event"]
    mirror.run()
    assert [r.operation for r in mirror.calendar.writes()] == ["patch"]


def plant_record(mirror: Mirror, visit_id: str, event_id: str) -> str:
    record_id = str(uuid.uuid4())
    mirror.pg.rows(
        "INSERT INTO calendar_event (id, visit_id, owner_subject, event_id, state, created_at) "
        "VALUES (%s, %s, %s, %s, 'pending', now()) RETURNING id",
        (record_id, visit_id, REP_A, event_id),
    )
    return record_id


def test_eko502_qa_schema_an_event_identifier_is_held_by_one_record_only(mirror: Mirror) -> None:
    _, _, visit_id = mirrored_visit(mirror)
    found = record(mirror.pg, visit_id)
    assert found is not None

    # Contrast: a second record of the same visit under a fresh identifier is accepted.
    plant_record(mirror, visit_id, found["event_id"][:-4] + "0000")

    with pytest.raises(psycopg.errors.UniqueViolation) as refused:
        plant_record(mirror, visit_id, found["event_id"])
    assert refused.value.diag.constraint_name == "uq_calendar_event_event_id"


def plant_job(mirror: Mirror, record_id: str, position: int) -> None:
    mirror.pg.rows(
        "INSERT INTO background_job (id, kind, record_id, attempts, due_at, created_at, position) "
        "VALUES (%s, 'update_event', %s, 0, now() + interval '1 day', now(), %s) RETURNING id",
        (str(uuid.uuid4()), record_id, position),
    )


def test_eko502_qa_schema_a_position_is_held_once_in_a_records_queue(mirror: Mirror) -> None:
    _, _, visit_id = mirrored_visit(mirror)
    found = record(mirror.pg, visit_id)
    assert found is not None
    plant_job(mirror, found["id"], 1)

    # Contrast: the next position of the same record is accepted.
    plant_job(mirror, found["id"], 2)

    with pytest.raises(psycopg.errors.UniqueViolation) as refused:
        plant_job(mirror, found["id"], 1)
    assert refused.value.diag.constraint_name == "uq_background_job_record_position"


def test_eko502_qa_schema_an_event_record_state_is_one_of_the_four(mirror: Mirror) -> None:
    _, _, visit_id = mirrored_visit(mirror)
    found = record(mirror.pg, visit_id)
    assert found is not None
    change = "UPDATE calendar_event SET state = %s WHERE id = %s RETURNING id"

    # Contrast: a state of the decided list is accepted.
    mirror.pg.rows(change, ("removal_not_carried_out", found["id"]))

    with pytest.raises(psycopg.errors.CheckViolation) as refused:
        mirror.pg.rows(change, ("archived", found["id"]))
    assert refused.value.diag.constraint_name == "ck_calendar_event_state"


def test_eko502_qa_schema_a_link_state_is_one_of_the_four(mirror: Mirror) -> None:
    """ADR-0006-C35 as restated by the addendum draft: the link-state CHECK admits exactly
    `linked`, `access_lost`, `unlinked` and `held_unused`."""
    mirrored_visit(mirror)
    change = "UPDATE calendar_link SET state = %s WHERE owner_subject = %s RETURNING id"

    # Contrast: the new state is accepted.
    assert mirror.pg.rows(change, ("held_unused", REP_A)) != []

    with pytest.raises(psycopg.errors.CheckViolation) as refused:
        mirror.pg.rows(change, ("held", REP_A))
    assert refused.value.diag.constraint_name == "ck_calendar_link_state"
