"""EKO-4-05 K-02 (ACT-3, ACT-4; ADR-0002 *Now, today*, ADR-0002-C13, C14): "today" of the reminders
read is the application clock's Europe/Warsaw day, taken at every read and never stored, and it is
the same "today" that decides each entry's Overdue, whatever the process zone.

Each pair reads the same stored action one second apart with no write in between. Run with the
process zone set to UTC and to America/New_York through `time.tzset`, which changes nothing on a
host that lacks it (Windows); there the zone counts only when `TZ` is set as the process starts,
for example `TZ=EST5EDT` (capability row 123). Runtime, on real PostgreSQL and the OIDC stub;
every value is synthetic.
"""

import time
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import REP_A, Crm
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko404.conftest import body, create, created_id, own_note, raw_action
from tests.runtime.eko405.conftest import answered, due_ids, reminders

pytestmark = pytest.mark.runtime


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
        self.clock = FakeClock(datetime(2026, 6, 1, 8, 0, tzinfo=UTC))
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.customer_a = customer(self.rep_a, "Gospodarstwo K02 405")
        self.note_a = own_note(self.rep_a, self.customer_a)

    def due(self, day: str) -> str:
        return created_id(create(self.rep_a, body(self.note_a, due_date=day)))


@pytest.fixture
def scene(crm: Crm) -> Scene:
    return Scene(crm)


@pytest.mark.parametrize(
    ("due", "before", "after"),
    [
        (
            "2027-01-01",
            datetime(2026, 12, 31, 22, 59, 59, tzinfo=UTC),
            datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC),
        ),
        (
            "2026-07-15",
            datetime(2026, 7, 14, 21, 59, 59, tzinfo=UTC),
            datetime(2026, 7, 14, 22, 0, 0, tzinfo=UTC),
        ),
        (
            "2027-03-29",
            datetime(2027, 3, 28, 21, 59, 59, tzinfo=UTC),
            datetime(2027, 3, 28, 22, 0, 0, tzinfo=UTC),
        ),
    ],
    ids=["winter", "summer", "dst-day"],
)
def test_k02_an_action_enters_at_the_warsaw_midnight_with_no_write(
    scene: Scene, process_zone: str, due: str, before: datetime, after: datetime
) -> None:
    action_id = scene.due(due)
    row = raw_action(scene.crm.pg, action_id)
    scene.clock.at = before
    assert due_ids(reminders(scene.rep_a)) == [], process_zone
    assert raw_action(scene.crm.pg, action_id) == row
    # Contrast: only the clock moves, by one second, with no write in between.
    scene.clock.at = after
    assert due_ids(reminders(scene.rep_a)) == [action_id], process_zone
    assert raw_action(scene.crm.pg, action_id) == row
    # And back: nothing was stored by the read that let it in.
    scene.clock.at = before
    assert due_ids(reminders(scene.rep_a)) == [], process_zone


def test_k02_membership_and_overdue_use_one_today(scene: Scene, process_zone: str) -> None:
    yesterday, today = scene.due("2026-12-31"), scene.due("2027-01-01")
    scene.clock.at = datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC)
    count, entries = answered(reminders(scene.rep_a))
    assert count == 2
    assert [(e["id"], e["overdue"]) for e in entries] == [(yesterday, True), (today, False)], (
        process_zone
    )


@pytest.mark.parametrize(
    "params",
    [
        {"today": "2099-01-01"},
        {"day": "2099-01-01"},
        {"date": "2099-01-01"},
        {"owner": "5a1e0301-0000-4000-8000-00000000000b"},
        {"owner_subject": "5a1e0301-0000-4000-8000-00000000000b"},
        {"subject": "5a1e0301-0000-4000-8000-00000000000b"},
        {"status": "done"},
    ],
    ids=lambda p: next(iter(p)),
)
def test_k02_edge_a_query_value_never_changes_the_set(scene: Scene, params: dict[str, str]) -> None:
    scene.due("2026-12-01")
    scene.due("2026-12-05")
    scene.clock.at = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    plain = reminders(scene.rep_a)
    with_value = reminders(scene.rep_a, **params)
    assert with_value.status_code in {200, 422}
    if with_value.status_code == 200:
        assert with_value.json() == plain.json()
    assert len(due_ids(plain)) == 1
