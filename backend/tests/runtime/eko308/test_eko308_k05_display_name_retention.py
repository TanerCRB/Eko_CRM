"""EKO-3-08 K-05 (ADR-0005 *Retention*, G-8 A, ADR-0005-C9 in part and C20's behavioural half;
ADR-0003-C7; the accepted addendum draft: the reference set is `customer.owner_subject`, the bound
is 180 x 24 h after the last login between UTC instants, inclusive). The worker's retention run,
`retention.run_once`, is the only remover of a copy: an unreferenced copy is gone by the bound, a
referenced one is kept, and a deactivated account changes neither its copy nor its customers.
"""

import uuid
from collections.abc import Callable
from datetime import timedelta

import pytest

from tests.runtime.eko201.conftest import refused_at_callback
from tests.runtime.eko301.conftest import created_id, stored_counts
from tests.runtime.eko308.conftest import (
    R1,
    R2,
    SESSION,
    Staff,
    copies,
    raw_copy_rows,
    run_retention,
)

pytestmark = pytest.mark.runtime

DAY = timedelta(hours=24)
BOUND = 180 * DAY
MAX_WAIT_SECONDS = 60.0
UNREFERENCED = R1
OWNER = R2


def customer_rows(staff: Staff) -> list[tuple[object, ...]]:
    return staff.pg.rows("SELECT to_jsonb(c)::text FROM customer c ORDER BY id")


def own_a_customer(staff: Staff, subject: str) -> None:
    created_id(staff.login(subject, ["rep"], "Olga Testowa"), {"name": "Ferma K05"})


def own_a_visit(staff: Staff, subject: str) -> None:
    """A visit `subject` owns, on a customer a subject with no copy owns: only the visit refers to
    `subject` (EKO-4-01, ADR-0005-C21 for `visit.owner_subject`). Planted through SQL, since no
    operation plans a visit on another owner's customer."""
    staff.login(subject, ["rep"], "Olga Testowa")
    customer_id, visit_id = str(uuid.uuid4()), str(uuid.uuid4())
    staff.pg.rows(
        "INSERT INTO customer (id, name, country, owner_subject) "
        "VALUES (%s, 'Ferma K05 wizyta', 'PL', %s) RETURNING id",
        (customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at) "
        "VALUES (%s, %s, %s, '2026-11-30T09:00:00Z', '2026-11-30T10:00:00Z') RETURNING id",
        (visit_id, customer_id, subject),
    )


# A subject that never logs in, so it holds no copy.
NO_COPY = "5a1e0308-0000-4000-8000-0000000000e1"


def author_a_note(staff: Staff, subject: str) -> None:
    """A note `subject` wrote, on a customer and a visit a subject with no copy owns: only the note
    refers to `subject` (EKO-4-03, ADR-0005-C21 for `note.author_subject`). Planted through SQL,
    since no operation writes a note on another owner's customer for a rep."""
    staff.login(subject, ["rep"], "Olga Testowa")
    customer_id, note_id = str(uuid.uuid4()), str(uuid.uuid4())
    staff.pg.rows(
        "INSERT INTO customer (id, name, country, owner_subject) "
        "VALUES (%s, 'Ferma K05 notatka', 'PL', %s) RETURNING id",
        (customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO note (id, customer_id, author_subject, text, by_manager, created_at) "
        "VALUES (%s, %s, %s, 'Notatka K05', false, '2026-11-30T09:00:00Z') RETURNING id",
        (note_id, customer_id, subject),
    )


def _note_of_no_copy(staff: Staff) -> str:
    """A note on a customer, both of a subject with no copy, so neither refers to the subject an
    action names."""
    customer_id, note_id = str(uuid.uuid4()), str(uuid.uuid4())
    staff.pg.rows(
        "INSERT INTO customer (id, name, country, owner_subject) "
        "VALUES (%s, 'Ferma K05 akcja', 'PL', %s) RETURNING id",
        (customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO note (id, customer_id, author_subject, text, by_manager, created_at) "
        "VALUES (%s, %s, %s, 'Notatka K05 akcja', false, '2026-11-30T09:00:00Z') RETURNING id",
        (note_id, customer_id, NO_COPY),
    )
    return note_id


def _plant_action(staff: Staff, owner: str, author: str) -> str:
    action_id = str(uuid.uuid4())
    staff.pg.rows(
        "INSERT INTO action (id, note_id, customer_id, owner_subject, author_subject, "
        "description, status, by_manager, created_at) SELECT %s, n.id, n.customer_id, %s, %s, "
        "'Akcja K05', 'to_do', false, '2026-11-30T09:00:00Z' FROM note n WHERE n.id = %s "
        "RETURNING id",
        (action_id, owner, author, _note_of_no_copy(staff)),
    )
    return action_id


def own_an_action(staff: Staff, subject: str) -> None:
    """An action `subject` owns and did not write, from a note on a customer of a subject with no
    copy: only `action.owner_subject` refers to `subject` (EKO-4-04, ADR-0005-C26). Planted
    through SQL, since no operation makes an action owned by another subject than the customer's
    owner."""
    staff.login(subject, ["rep"], "Olga Testowa")
    _plant_action(staff, subject, NO_COPY)


def author_an_action(staff: Staff, subject: str) -> None:
    """An action `subject` wrote and does not own: only `action.author_subject` refers to it."""
    staff.login(subject, ["manager"], "Olga Testowa")
    _plant_action(staff, NO_COPY, subject)


def change_an_action(staff: Staff, subject: str) -> None:
    """A status change `subject` made on an action it neither owns nor wrote: only
    `action_status_change.changer_subject` refers to it."""
    staff.login(subject, ["manager"], "Olga Testowa")
    action_id = _plant_action(staff, NO_COPY, NO_COPY)
    staff.pg.rows(
        "INSERT INTO action_status_change (id, action_id, position, from_status, to_status, "
        "changer_subject, by_manager, changed_at) VALUES (%s, %s, 1, 'to_do', 'done', %s, true, "
        "'2026-11-30T10:00:00Z') RETURNING id",
        (str(uuid.uuid4()), action_id, subject),
    )


def mark_a_transfer(staff: Staff, subject: str) -> None:
    """A calendar-transfer mark naming `subject` as a visit's previous owner, on a visit and a
    customer of a subject with no copy: only `visit_calendar_transfer.from_owner_subject` refers
    to `subject` (EKO-3-07, ADR-0005-C27). Planted through SQL: the reassignment that writes a mark
    also makes the target the visit's owner."""
    staff.login(subject, ["rep"], "Olga Testowa")
    customer_id, visit_id = str(uuid.uuid4()), str(uuid.uuid4())
    staff.pg.rows(
        "INSERT INTO customer (id, name, country, owner_subject) "
        "VALUES (%s, 'Ferma K05 przeniesienie', 'PL', %s) RETURNING id",
        (customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at) "
        "VALUES (%s, %s, %s, '2026-12-10T09:00:00Z', '2026-12-10T10:00:00Z') RETURNING id",
        (visit_id, customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO visit_calendar_transfer (visit_id, from_owner_subject, reassigned_at) "
        "VALUES (%s, %s, '2026-12-03T12:00:00Z') RETURNING visit_id",
        (visit_id, subject),
    )


def own_a_calendar_link(staff: Staff, subject: str) -> None:
    """A calendar link `subject` holds: only `calendar_link.owner_subject` refers to it (EKO-5-01,
    ADR-0005-C21). Planted through SQL: linking needs the provider."""
    staff.login(subject, ["rep"], "Olga Testowa")
    staff.pg.rows(
        "INSERT INTO calendar_link (id, owner_subject, token, granted_scope, state, "
        "linked_at) VALUES (%s, %s, NULL, 'scope', 'access_lost', '2026-12-04T10:00:00Z') "
        "RETURNING id",
        (str(uuid.uuid4()), subject),
    )


def start_a_calendar_link(staff: Staff, subject: str) -> None:
    """A link transaction `subject` started: only `calendar_link_transaction.owner_subject`
    refers to it (EKO-5-01, ADR-0005-C21). Planted through SQL, past the worker's purge."""
    staff.login(subject, ["rep"], "Olga Testowa")
    staff.pg.rows(
        "INSERT INTO calendar_link_transaction (id, owner_subject, session_hash, state_hash, "
        "verifier, created_at) VALUES (%s, %s, 'h', %s, %s, '2026-12-04T10:00:00Z') "
        "RETURNING id",
        (str(uuid.uuid4()), subject, str(uuid.uuid4()), b"sealed"),
    )


def own_a_calendar_event(staff: Staff, subject: str) -> None:
    """An event record naming `subject` as the owner of the calendar it is in, on a visit and a
    customer of a subject with no copy: only `calendar_event.owner_subject` refers to `subject`
    (EKO-5-02, ADR-0005-C28). Planted through SQL: a record is written with its visit's owner."""
    staff.login(subject, ["rep"], "Olga Testowa")
    customer_id, visit_id = str(uuid.uuid4()), str(uuid.uuid4())
    staff.pg.rows(
        "INSERT INTO customer (id, name, country, owner_subject) "
        "VALUES (%s, 'Ferma K05 wydarzenie', 'PL', %s) RETURNING id",
        (customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO visit (id, customer_id, owner_subject, starts_at, ends_at) "
        "VALUES (%s, %s, %s, '2026-12-10T09:00:00Z', '2026-12-10T10:00:00Z') RETURNING id",
        (visit_id, customer_id, NO_COPY),
    )
    staff.pg.rows(
        "INSERT INTO calendar_event (id, visit_id, owner_subject, event_id, state, created_at) "
        "VALUES (%s, %s, %s, %s, 'pending', '2026-12-08T12:00:00Z') RETURNING id",
        (str(uuid.uuid4()), visit_id, subject, f"k05{uuid.uuid4().hex}"),
    )


# Each column of the reference set and how a test makes a record that refers to a subject there.
REFERRING: dict[str, Callable[[Staff, str], None]] = {
    "customer.owner_subject": own_a_customer,
    "visit.owner_subject": own_a_visit,
    "note.author_subject": author_a_note,
    "action.owner_subject": own_an_action,
    "action.author_subject": author_an_action,
    "action_status_change.changer_subject": change_an_action,
    "visit_calendar_transfer.from_owner_subject": mark_a_transfer,
    "calendar_link.owner_subject": own_a_calendar_link,
    "calendar_link_transaction.owner_subject": start_a_calendar_link,
    "calendar_event.owner_subject": own_a_calendar_event,
}


def test_k05_the_planters_cover_the_code_reference_set() -> None:
    from app.data.staff import REFERENCE_SET

    assert {f"{c.table.name}.{c.name}" for c in REFERENCE_SET} == set(REFERRING)


def test_k05_an_unreferenced_copy_is_gone_by_180_days_after_the_last_login(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = staff.clock.now()
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    staff.clock.at = t + 179 * DAY
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED in copies(staff.pg)
    staff.clock.at = t + BOUND - timedelta(microseconds=1)
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED in copies(staff.pg)
    staff.clock.at = t + BOUND
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED not in copies(staff.pg)


def test_k05_an_unreferenced_copy_is_gone_one_day_after_the_bound(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = staff.clock.now()
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    staff.clock.at = t + 181 * DAY
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert copies(staff.pg) == {}


@pytest.mark.parametrize("column", sorted(REFERRING))
def test_k05_a_referenced_copy_is_kept_past_the_bound(
    staff: Staff, monkeypatch: pytest.MonkeyPatch, column: str
) -> None:
    t = staff.clock.now()
    REFERRING[column](staff, OWNER)
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    staff.clock.at = t + 181 * DAY
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert set(copies(staff.pg)) == {OWNER}


def test_k05_contrast_a_new_login_moves_the_bound(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = staff.clock.now()
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    staff.clock.at = t + 100 * DAY
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    staff.clock.at = t + 181 * DAY
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED in copies(staff.pg)
    staff.clock.at = t + 280 * DAY
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED not in copies(staff.pg)


def test_k05_edge_a_new_login_after_deletion_stores_the_copy_again(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = staff.clock.now()
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    staff.clock.at = t + BOUND
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED not in copies(staff.pg)
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    assert copies(staff.pg)[UNREFERENCED].last_login_at == t + BOUND


def test_k05_the_worker_wakes_by_the_next_copy_bound(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = staff.clock.now()
    staff.login(UNREFERENCED, ["rep"], "Urszula Testowa")
    # Past every session and transaction bound, 30 s before the copy's.
    staff.clock.at = t + BOUND - timedelta(seconds=30)
    wait = run_retention(staff.pg, staff.clock, monkeypatch)
    assert stored_counts(staff.pg)["customer"] == 0
    assert staff.pg.rows("SELECT count(*) FROM app_session") == [(0,)]
    assert wait == pytest.approx(30.0)
    staff.clock.at = t + BOUND
    run_retention(staff.pg, staff.clock, monkeypatch)
    assert UNREFERENCED not in copies(staff.pg)


def test_k05_edge_a_kept_copy_past_its_bound_does_not_make_the_worker_spin(
    staff: Staff, monkeypatch: pytest.MonkeyPatch
) -> None:
    t = staff.clock.now()
    own_a_customer(staff, OWNER)
    staff.clock.at = t + 181 * DAY
    assert run_retention(staff.pg, staff.clock, monkeypatch) == MAX_WAIT_SECONDS
    assert set(copies(staff.pg)) == {OWNER}


def test_k05_a_refused_refresh_changes_neither_the_copy_nor_the_customers(staff: Staff) -> None:
    browser = staff.login(OWNER, ["rep"], "Olga Testowa")
    created_id(browser, {"name": "Ferma K05"})
    copy_before, customers_before = raw_copy_rows(staff.pg), customer_rows(staff)
    staff.stub.refresh_mode = "refuse"
    staff.clock.advance(seconds=staff.stub.access_lifespan_seconds + 1)
    assert browser.send("GET", SESSION).status_code == 401
    assert staff.pg.rows("SELECT count(*) FROM app_session WHERE subject = %s", (OWNER,)) == [(0,)]
    assert raw_copy_rows(staff.pg) == copy_before
    assert customer_rows(staff) == customers_before


def test_k05_a_refused_next_login_changes_neither_the_copy_nor_the_customers(
    staff: Staff,
) -> None:
    own_a_customer(staff, OWNER)
    copy_before, customers_before = raw_copy_rows(staff.pg), customer_rows(staff)
    staff.stub.code_mode = "refuse"
    staff.clock.advance(hours=1)
    staff.stub.access_overrides = {"name": "Olga Zmieniona"}
    browser = staff.crm.open_browser(staff.app)
    assert refused_at_callback(browser.login())
    assert raw_copy_rows(staff.pg) == copy_before
    assert customer_rows(staff) == customers_before
    # Contrast: the same account, not deactivated, logging in with a changed name changes it.
    staff.stub.code_mode = "answer"
    staff.login(OWNER, ["rep"], "Olga Zmieniona")
    assert raw_copy_rows(staff.pg) != copy_before
    assert copies(staff.pg)[OWNER].display_name == "Olga Zmieniona"
