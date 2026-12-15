"""EKO-5-03, R-03 of fix round 1 (the draft addendum's amendments of 2026-12-14, section 4;
ADR-0006-C36 and C41 as amended): the adapter's list carries `timeMin`, the instant it is given,
in RFC 3339 with an explicit UTC offset, the same on every page; an instant without an offset is
refused before any request. Against the Google test double on a local port; every value is
synthetic.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone

import pytest

from tests.support import google_double as gd
from tests.unit.test_eko503_k02_adapter_tells_an_all_day_event import (
    ENVIRONMENT,
    EVENT_ID,
    GRANT,
    adapter,
    marked,
)


@pytest.fixture
def double() -> Iterator[gd.Double]:
    with gd.DoubleServer() as running:
        running.redirect_uri = "https://app.test/google-link/callback"
        yield running


def test_eko503_r03_the_list_carries_the_window_bound_on_every_page(double: gd.Double) -> None:
    for number in range(3):
        double.calendar.plant(
            GRANT, f"{EVENT_ID[:-1]}{number}",
            marked({"dateTime": "2026-12-02T10:00:00+01:00"},
                   {"dateTime": "2026-12-02T11:00:00+01:00"}),
        )  # fmt: skip
    double.calendar.page_size = 2
    # Given in another zone: sent as the same instant, in UTC.
    after = datetime(2026, 12, 1, 9, 30, tzinfo=timezone(timedelta(hours=1)))

    found = adapter(double).list_events(GRANT, ENVIRONMENT, ends_after=after)

    assert len(found) == 3
    lists = double.calendar.lists()
    assert len(lists) == 2
    assert [r.params.get("timeMin") for r in lists] == [["2026-12-01T08:30:00+00:00"]] * 2


def test_eko503_r03_the_double_lists_only_events_ending_after_the_bound(double: gd.Double) -> None:
    """The double's own `timeMin` (exclusive, on the event's end; an all-day end is Warsaw
    midnight of its date), which the runtime tests rely on."""
    start = {"dateTime": "2026-12-01T22:00:00+01:00"}
    shapes = {
        "0": {"dateTime": "2026-12-02T00:30:00+01:00"},  # 23:30 UTC on the 1st: the bound itself
        "1": {"dateTime": "2026-12-02T00:31:00+01:00"},  # one minute after it
        "2": {"date": "2026-12-02"},  # Warsaw midnight: 23:00 UTC on the 1st, before the bound
    }
    for suffix, end in shapes.items():
        double.calendar.plant(GRANT, f"{EVENT_ID[:-1]}{suffix}", marked(start, end))

    found = adapter(double).list_events(
        GRANT, ENVIRONMENT, ends_after=datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
    )

    assert [e.event_id for e in found] == [f"{EVENT_ID[:-1]}1"]


def test_eko503_r03_an_instant_without_an_offset_is_refused_before_any_request(
    double: gd.Double,
) -> None:
    with pytest.raises(ValueError):
        adapter(double).list_events(GRANT, ENVIRONMENT, ends_after=datetime(2026, 12, 1, 9, 30))
    assert double.calendar.all() == []
