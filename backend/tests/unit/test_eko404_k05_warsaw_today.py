"""EKO-4-04 K-05, unit half (ACT-3; ADR-0002 *Now, today*, ADR-0002-C14, the backend's first
"today"): "today" is the Europe/Warsaw calendar date of the injected clock's instant, computed with
`zoneinfo`, whatever the process zone; its day range is the half-open range between that date's
Warsaw midnights. Overdue is true exactly when a due day is before that date and the status is
neither Done nor Cancelled.

Run with the process zone set to UTC and to America/New_York where the platform can change it
(`time.tzset`). The HTTP half: `tests/runtime/eko404/test_eko404_k05_*.py`.
"""

import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.domain import warsaw
from app.domain.actions import ActionStatus, is_overdue


@pytest.fixture(autouse=True, params=["UTC", "America/New_York"])
def process_zone(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    zone: str = request.param
    monkeypatch.setenv("TZ", zone)
    if hasattr(time, "tzset"):
        time.tzset()
    yield zone
    monkeypatch.undo()
    if hasattr(time, "tzset"):
        time.tzset()


def test_k05_c14_today_after_warsaw_midnight_in_october_and_its_day_range() -> None:
    today = warsaw.today_of(datetime(2026, 10, 22, 22, 30, tzinfo=UTC))
    assert today == date(2026, 10, 23)
    found = warsaw.period_of(today, today)
    assert (found.starts, found.ends) == (
        datetime(2026, 10, 22, 22, 0, tzinfo=UTC),
        datetime(2026, 10, 23, 22, 0, tzinfo=UTC),
    )


def test_k05_c14_today_after_warsaw_midnight_on_new_year() -> None:
    assert warsaw.today_of(datetime(2026, 12, 31, 23, 30, tzinfo=UTC)) == date(2027, 1, 1)


@pytest.mark.parametrize(
    ("instant", "today"),
    [
        (datetime(2026, 12, 31, 22, 59, 59, tzinfo=UTC), date(2026, 12, 31)),
        (datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC), date(2027, 1, 1)),
        (datetime(2026, 7, 14, 21, 59, 59, tzinfo=UTC), date(2026, 7, 14)),
        (datetime(2026, 7, 14, 22, 0, 0, tzinfo=UTC), date(2026, 7, 15)),
        # The same instant written with another offset is the same Warsaw date.
        (datetime(2026, 7, 14, 18, 0, 0, tzinfo=timezone(timedelta(hours=-4))), date(2026, 7, 15)),
    ],
)
def test_k05_today_turns_at_the_warsaw_midnight_in_winter_and_summer(
    instant: datetime, today: date
) -> None:
    assert warsaw.today_of(instant) == today


def test_k05_edge_an_instant_without_an_offset_is_refused() -> None:
    with pytest.raises(ValueError):
        warsaw.today_of(datetime(2026, 12, 1, 12, 0))


OPEN = [ActionStatus.TO_DO, ActionStatus.IN_PROGRESS]
CLOSED = [ActionStatus.DONE, ActionStatus.CANCELLED]


@pytest.mark.parametrize(
    ("instant", "overdue"),
    [
        (datetime(2026, 12, 31, 22, 59, 59, tzinfo=UTC), False),
        (datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC), True),
    ],
)
def test_k05_overdue_around_the_warsaw_new_year_midnight(instant: datetime, overdue: bool) -> None:
    today = warsaw.today_of(instant)
    for status in OPEN:
        assert is_overdue(date(2026, 12, 31), status, today) is overdue


@pytest.mark.parametrize(
    ("instant", "overdue"),
    [
        (datetime(2026, 7, 14, 21, 59, 59, tzinfo=UTC), False),
        (datetime(2026, 7, 14, 22, 0, 0, tzinfo=UTC), True),
    ],
)
def test_k05_overdue_around_a_summer_warsaw_midnight(instant: datetime, overdue: bool) -> None:
    assert is_overdue(date(2026, 7, 14), ActionStatus.TO_DO, warsaw.today_of(instant)) is overdue


def test_k05_due_today_is_not_overdue() -> None:
    for status in OPEN:
        assert is_overdue(date(2026, 12, 1), status, date(2026, 12, 1)) is False


def test_k05_no_due_date_is_never_overdue() -> None:
    for status in [*OPEN, *CLOSED]:
        assert is_overdue(None, status, date(2099, 1, 1)) is False


def test_k05_done_and_cancelled_with_a_past_due_date_are_not_overdue() -> None:
    for status in CLOSED:
        assert is_overdue(date(2026, 1, 1), status, date(2026, 12, 1)) is False


def test_k05_contrast_one_instant_in_progress_is_overdue_and_done_is_not() -> None:
    today = date(2026, 12, 1)
    assert is_overdue(date(2026, 11, 30), ActionStatus.IN_PROGRESS, today) is True
    assert is_overdue(date(2026, 11, 30), ActionStatus.DONE, today) is False
