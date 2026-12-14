"""EKO-5-03 K-02, the adapter half (the draft addendum, section 4, Q-A2 A; ADR-0006-C36 restated):
for a listed and a directly read event, the all-day field is true exactly when `start` or `end` is
a `date`; a timed event spanning midnight to midnight reads false; an all-day event raises no
outcome. And the list (K-01, ADR-0006-C41): it filters on the environment key, asks only for the
read-back and paging fields, follows every page, and a list answered 404 is a failed read, not
"no events". Against the Google test double on a local port; every value is synthetic.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.support import google_double as gd

GRANT = "rt-503-adapter"
ENVIRONMENT = "eko503-unit"
EVENT_ID = "abcdefghij0123456789v0503"
# A window bound before every planted event's end (the list's `ends_after`, R-03).
BEFORE = datetime(2026, 11, 1, tzinfo=UTC)


@pytest.fixture
def double() -> Iterator[gd.Double]:
    with gd.DoubleServer() as running:
        running.redirect_uri = "https://app.test/google-link/callback"
        yield running


def adapter(double: gd.Double) -> Any:
    from app.integrations.google import Endpoints, GoogleCalendarProvider

    return GoogleCalendarProvider(
        client_id=gd.CLIENT_ID,
        client_secret=gd.CLIENT_SECRET,
        redirect_uri=double.redirect_uri,
        http=httpx.Client(timeout=5.0),
        endpoints=Endpoints(
            authorization=double.authorization_endpoint,
            exchange_endpoint=double.token_endpoint,
            revocation=double.revocation_endpoint,
            calendar=double.calendar_endpoint,
        ),
    )


def marked(start: dict[str, str], end: dict[str, str]) -> dict[str, Any]:
    return {
        "start": start,
        "end": end,
        "extendedProperties": {"private": {"eko": f"{ENVIRONMENT}:visit", "eko_env": ENVIRONMENT}},
    }


SHAPES = {
    "timed-midnight-to-midnight": (
        {"dateTime": "2026-12-02T00:00:00+01:00"},
        {"dateTime": "2026-12-03T00:00:00+01:00"},
        False,
    ),
    "all-day": ({"date": "2026-12-02"}, {"date": "2026-12-03"}, True),
    "all-day-several": ({"date": "2026-12-02"}, {"date": "2026-12-05"}, True),
    "date-start-only": ({"date": "2026-12-02"}, {"dateTime": "2026-12-03T00:00:00+01:00"}, True),
    "date-end-only": ({"dateTime": "2026-12-02T00:00:00+01:00"}, {"date": "2026-12-03"}, True),
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_eko503_k02_the_all_day_field_on_a_listed_and_a_read_event(
    double: gd.Double, shape: str
) -> None:
    start, end, all_day = SHAPES[shape]
    double.calendar.plant(GRANT, EVENT_ID, marked(start, end))
    provider = adapter(double)

    [listed] = provider.list_events(GRANT, ENVIRONMENT, ends_after=BEFORE)
    read = provider.read_event(GRANT, EVENT_ID)

    assert read is not None
    assert (listed.all_day, read.all_day) == (all_day, all_day)
    assert listed == read


def test_eko503_k01_the_list_filters_asks_for_read_back_fields_and_follows_every_page(
    double: gd.Double,
) -> None:
    for number in range(3):
        double.calendar.plant(
            GRANT, f"{EVENT_ID[:-1]}{number}",
            marked({"dateTime": "2026-12-02T10:00:00+01:00"},
                   {"dateTime": "2026-12-02T11:00:00+01:00"}),
        )  # fmt: skip
    double.calendar.plant(GRANT, f"{EVENT_ID[:-1]}9", {
        "start": {"dateTime": "2026-12-02T10:00:00+01:00"},
        "end": {"dateTime": "2026-12-02T11:00:00+01:00"},
    })  # fmt: skip
    double.calendar.page_size = 2

    found = adapter(double).list_events(GRANT, ENVIRONMENT, ends_after=BEFORE)

    assert sorted(e.event_id for e in found) == [f"{EVENT_ID[:-1]}{n}" for n in range(3)]
    lists = double.calendar.lists()
    assert len(lists) == 2
    for request in lists:
        assert request.params["privateExtendedProperty"] == [f"eko_env={ENVIRONMENT}"]
        [fields] = request.params["fields"]
        assert fields == (
            "items(id,status,start,end,updated,etag,extendedProperties/private),nextPageToken"
        )
        assert request.params.get("showDeleted") in (None, ["false"])


@pytest.mark.parametrize("mode", [gd.NOT_FOUND, gd.SERVER_ERROR, gd.BAD_REQUEST])
def test_eko503_k04_a_failed_list_is_unavailable_not_empty(double: gd.Double, mode: str) -> None:
    from app.integrations.calendar import ProviderUnavailable

    double.calendar.modes["list"] = mode
    with pytest.raises(ProviderUnavailable):
        adapter(double).list_events(GRANT, ENVIRONMENT, ends_after=BEFORE)


def test_eko503_k01_every_create_and_update_body_holds_the_environment_key(
    double: gd.Double,
) -> None:
    from datetime import UTC, datetime

    from app.integrations.calendar import EventContent

    content = EventContent(
        title="Wizyta: Testowa", description="", location=None,
        starts_at=datetime(2026, 12, 2, 9, tzinfo=UTC),
        ends_at=datetime(2026, 12, 2, 10, tzinfo=UTC),
        marker=f"{ENVIRONMENT}:visit",
    )  # fmt: skip
    provider = adapter(double)
    created = provider.create_event(GRANT, EVENT_ID, content)
    provider.update_event(GRANT, EVENT_ID, content, created.version)

    for request in double.calendar.writes():
        assert request.body["extendedProperties"]["private"] == {
            "eko": f"{ENVIRONMENT}:visit", "eko_env": ENVIRONMENT,
        }  # fmt: skip
