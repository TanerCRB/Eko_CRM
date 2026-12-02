"""EKO-4-04 K-05 (ACT-3; ADR-0002 *Now, today*, ADR-0002-C13, C14; the EKO-4-04 addendum's
ADR-0005-C26): every action answer carries Overdue computed at read time from the application
clock's Europe/Warsaw day, never stored and never accepted from a request, and no action or
status-change answer carries a staff subject.

The application's clock is a fake of its own, apart from the one the login and the OIDC stub share,
so moving it changes nothing but "now" for the action operations. Run with the process zone set
to UTC and to America/New_York where the platform can change it. Runtime, on real PostgreSQL and
the OIDC stub; every value is synthetic. The date function alone:
`tests/unit/test_eko404_k05_warsaw_today.py`.
"""

import time
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, Crm
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko403.conftest import set_display_name
from tests.runtime.eko404.conftest import (
    CANCELLED,
    DONE,
    IN_PROGRESS,
    SORTED_ACTION_KEYS,
    SORTED_CHANGE_KEYS,
    TO_DO,
    action_count,
    action_rows,
    body,
    change,
    change_count,
    change_with,
    create,
    created,
    created_id,
    edit,
    every_action,
    history,
    items,
    of_customer,
    of_note,
    ok,
    own_note,
    raw_action,
    read,
    set_status,
)

pytestmark = pytest.mark.runtime

NAMES = {REP_A: "Anna Terminowa", MANAGER: "Marek Zegarowy"}


@pytest.fixture(params=["UTC", "America/New_York"])
def process_zone(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    zone: str = request.param
    monkeypatch.setenv("TZ", zone)
    if hasattr(time, "tzset"):
        time.tzset()
    yield zone
    monkeypatch.undo()
    if hasattr(time, "tzset"):
        time.tzset()


class Scene:
    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(datetime(2026, 7, 1, 8, 0, tzinfo=UTC))
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        for subject, name in NAMES.items():
            set_display_name(crm.pg, subject, name)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K05 404")
        self.note_a = own_note(self.rep_a, self.customer_a)

    def due(self, day: str | None, status: str = TO_DO) -> str:
        action_id = created_id(create(self.rep_a, body(self.note_a, due_date=day)))
        if status != TO_DO:
            set_status(self.crm.pg, action_id, status)
        return action_id

    def overdue(self, action_id: str) -> set[bool]:
        """Overdue as every read answers it: by identifier, every list, the note's and the
        customer's lists, for the owner and the manager."""
        found = set()
        for browser in (self.rep_a, self.manager):
            found.add(ok(read(browser, action_id))["overdue"])
            for listed in (
                every_action(browser),
                of_note(browser, self.note_a),
                of_customer(browser, self.customer_a),
            ):
                found |= {a["overdue"] for a in items(listed) if a["id"] == action_id}
        return found


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.mark.parametrize(
    ("due", "before", "after"),
    [
        (
            "2026-12-31",
            datetime(2026, 12, 31, 22, 59, 59, tzinfo=UTC),
            datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC),
        ),
        (
            "2026-07-14",
            datetime(2026, 7, 14, 21, 59, 59, tzinfo=UTC),
            datetime(2026, 7, 14, 22, 0, 0, tzinfo=UTC),
        ),
    ],
    ids=["winter", "summer"],
)
def test_k05_overdue_turns_at_the_warsaw_midnight_with_no_write(
    scene: Scene, process_zone: str, due: str, before: datetime, after: datetime
) -> None:
    action_id = scene.due(due)
    row = raw_action(scene.crm.pg, action_id)
    scene.clock.at = before
    assert scene.overdue(action_id) == {False}, process_zone
    # Contrast: only the clock moves, by one second, with no write in between.
    scene.clock.at = after
    assert scene.overdue(action_id) == {True}, process_zone
    assert raw_action(scene.crm.pg, action_id) == row


def test_k05_due_today_and_no_due_date_are_not_overdue(scene: Scene) -> None:
    scene.clock.at = datetime(2026, 12, 1, 22, 59, tzinfo=UTC)
    today, none = scene.due("2026-12-01"), scene.due(None)
    assert scene.overdue(today) == {False}
    assert scene.overdue(none) == {False}
    scene.clock.at = datetime(2099, 1, 1, tzinfo=UTC)
    assert scene.overdue(none) == {False}


def test_k05_done_and_cancelled_with_a_past_due_date_are_not_overdue(scene: Scene) -> None:
    scene.clock.at = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    for status in (DONE, CANCELLED):
        assert scene.overdue(scene.due("2026-11-01", status)) == {False}, status


def test_k05_contrast_in_progress_past_due_is_overdue_and_done_is_not(scene: Scene) -> None:
    scene.clock.at = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    action_id = scene.due("2026-11-30", IN_PROGRESS)
    assert scene.overdue(action_id) == {True}
    assert ok(change(scene.rep_a, action_id, DONE))["overdue"] is False
    assert scene.overdue(action_id) == {False}


def test_k05_cancelled_back_to_to_do_with_a_past_due_date_becomes_overdue(scene: Scene) -> None:
    scene.clock.at = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    action_id = scene.due("2026-11-30", CANCELLED)
    assert scene.overdue(action_id) == {False}
    assert ok(change(scene.rep_a, action_id, TO_DO))["overdue"] is True
    assert scene.overdue(action_id) == {True}


def test_k05_a_past_due_day_is_accepted_and_overdue_at_once(scene: Scene) -> None:
    scene.clock.at = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    shown = created(create(scene.rep_a, body(scene.note_a, due_date="2026-11-30")))
    assert shown["overdue"] is True


@pytest.mark.parametrize("spelling", ["overdue", "Overdue", "is_overdue", "overdue_at"])
def test_k05_a_body_naming_overdue_is_a_422_and_stores_nothing(scene: Scene, spelling: str) -> None:
    action_id = scene.due("2026-11-30")
    rows, count = action_rows(scene.crm.pg), action_count(scene.crm.pg)
    for refused in (
        create(scene.rep_a, {**body(scene.note_a), spelling: False}),
        edit(scene.rep_a, action_id, {"description": "x", spelling: False}),
        change_with(scene.rep_a, action_id, {"status": DONE, spelling: False}),
    ):
        assert refused.status_code == 422, spelling
        assert [e["type"] for e in refused.json()["detail"]] == ["extra_forbidden"], spelling
    assert action_rows(scene.crm.pg) == rows
    assert (action_count(scene.crm.pg), change_count(scene.crm.pg)) == (count, 0)


def test_k05_no_column_of_the_action_tables_holds_overdue(crm: Crm) -> None:
    columns = [
        name
        for (name,) in crm.pg.rows(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name IN ('action', 'action_status_change')"
        )
    ]
    assert columns, "no action table: the check would pass vacuously"
    assert [c for c in columns if "overdue" in c or "late" in c] == []


def test_k05_action_and_history_answers_name_people_without_a_staff_subject(
    scene: Scene,
) -> None:
    manager_note = own_note(scene.manager, scene.customer_a, "Notatka kierownika")
    action_id = created_id(create(scene.manager, body(manager_note)))
    ok(change(scene.manager, action_id, DONE))
    ok(change(scene.rep_a, action_id, TO_DO))
    answers = [
        read(scene.rep_a, action_id),
        read(scene.manager, action_id),
        every_action(scene.rep_a),
        every_action(scene.manager),
        of_note(scene.manager, manager_note),
        of_customer(scene.rep_a, scene.customer_a),
        history(scene.rep_a, action_id),
        history(scene.manager, action_id),
    ]
    for response in answers:
        assert response.status_code == 200
        for subject in (REP_A, MANAGER):
            assert subject not in response.text
    shown = ok(answers[0])
    assert sorted(shown) == SORTED_ACTION_KEYS
    assert (shown["owner_name"], shown["author_name"], shown["by_manager"]) == (
        NAMES[REP_A],
        NAMES[MANAGER],
        True,
    )
    rows = items(answers[6])
    assert all(sorted(r) == SORTED_CHANGE_KEYS for r in rows)
    assert [(r["changer_name"], r["by_manager"], r["changed_by_caller"]) for r in rows] == [
        (NAMES[MANAGER], True, False),
        (NAMES[REP_A], False, True),
    ]
