"""EKO-5-02, the Google adapter's event operations (C-1 A; the addendum draft, section 6,
ADR-0006-C36; ADR-0006 *Event content*, *What is read back*, *Logging*): event operations
answered conflict, precondition failed, not found or gone, and a refusal that is not a rate limit,
raise the four neutral outcomes; a rate limit, a server error and a dropped connection stay
`ProviderUnavailable`; a refused refresh stays `GrantRefused`; `read_event` returns the read-back
fields. Against the Google test double on a local port; every value is synthetic.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.support import google_double as gd

GRANT = "rt-c36"
STARTS = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)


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


def content(marker: str = "env:visit") -> Any:
    from app.integrations.calendar import EventContent

    return EventContent(
        title="Wizyta: Testowa",
        description="+48600100200",
        location="ul. Polna 5, 00-950 Testowo, PL",
        starts_at=STARTS,
        ends_at=STARTS.replace(hour=10),
        marker=marker,
    )


EVENT_ID = "abcdefghij0123456789v0000"


def outcome(name: str) -> type[Exception]:
    from app.integrations import calendar

    found: type[Exception] = getattr(calendar, name)
    return found


def test_eko502_c36_create_read_update_delete_round_trip(double: gd.Double) -> None:
    provider = adapter(double)
    created = provider.create_event(GRANT, EVENT_ID, content())
    assert created.event_id == EVENT_ID
    read = provider.read_event(GRANT, EVENT_ID)
    assert read is not None
    assert (read.starts_at, read.ends_at, read.cancelled, read.marker) == (
        STARTS, STARTS.replace(hour=10), False, "env:visit",
    )  # fmt: skip
    assert read.updated_at == created.updated_at
    updated = provider.update_event(GRANT, EVENT_ID, content(), read.version)
    assert updated.updated_at > created.updated_at
    provider.delete_event(GRANT, EVENT_ID)
    gone = provider.read_event(GRANT, EVENT_ID)
    assert gone is not None and gone.cancelled
    assert {r.grant for r in double.calendar.all()} == {GRANT}


CASES: dict[str, tuple[Callable[[Any], object], str, str]] = {
    "create-conflict": (lambda p: p.create_event(GRANT, EVENT_ID, content()), "insert", "exists"),
    "create-bad-request": (
        lambda p: p.create_event(GRANT, EVENT_ID, content()),
        "insert",
        gd.BAD_REQUEST,
    ),
    "create-forbidden": (
        lambda p: p.create_event(GRANT, EVENT_ID, content()),
        "insert",
        gd.FORBIDDEN,
    ),  # fmt: skip
    "update-precondition": (
        lambda p: p.update_event(GRANT, EVENT_ID, content(), '"stale"'),
        "patch",
        "stale",
    ),
    "update-absent": (lambda p: p.update_event(GRANT, "nothere00", content(), '"x"'), "patch", "-"),
    "delete-absent": (lambda p: p.delete_event(GRANT, "nothere00"), "delete", "-"),
    "delete-gone": (lambda p: p.delete_event(GRANT, EVENT_ID), "delete", "deleted"),
}
EXPECTED = {
    "create-conflict": "EventExists",
    "create-bad-request": "EventRejected",
    "create-forbidden": "EventRejected",
    "update-precondition": "VersionRefused",
    "update-absent": "EventGone",
    "delete-absent": "EventGone",
    "delete-gone": "EventGone",
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_eko502_c36_event_answers_raise_the_neutral_outcomes(double: gd.Double, case: str) -> None:
    provider = adapter(double)
    call, operation, setup = CASES[case]
    if setup in ("exists", "stale", "deleted"):
        provider.create_event(GRANT, EVENT_ID, content())
    if setup == "deleted":
        provider.delete_event(GRANT, EVENT_ID)
    if setup in (gd.BAD_REQUEST, gd.FORBIDDEN):
        double.calendar.script[operation] = [setup]
    with pytest.raises(outcome(EXPECTED[case])):
        call(provider)


@pytest.mark.parametrize("mode", [gd.RATE_LIMIT, gd.RATE_LIMIT_403, gd.SERVER_ERROR, gd.DROP])
def test_eko502_c36_a_rate_limit_or_failure_stays_unavailable(double: gd.Double, mode: str) -> None:
    from app.integrations.calendar import ProviderUnavailable

    provider = adapter(double)
    double.calendar.script["insert"] = [mode]
    double.calendar.retry_after = "120"
    with pytest.raises(ProviderUnavailable) as raised:
        provider.create_event(GRANT, EVENT_ID, content())
    if mode in (gd.RATE_LIMIT, gd.RATE_LIMIT_403):
        assert raised.value.retry_after == 120.0


def test_eko502_c36_a_refused_refresh_stays_grant_refused(double: gd.Double) -> None:
    from app.integrations.calendar import GrantRefused

    provider = adapter(double)
    double.refresh_mode = gd.INVALID_GRANT
    with pytest.raises(GrantRefused):
        provider.create_event(GRANT, EVENT_ID, content())
    assert double.calendar.all() == []


def test_eko502_c36_read_of_an_absent_event_is_none(double: gd.Double) -> None:
    assert adapter(double).read_event(GRANT, "nothere00") is None


def test_eko502_c36_link_operations_keep_their_mapping(double: gd.Double) -> None:
    from app.integrations.calendar import GrantRefused, ProviderUnavailable

    provider = adapter(double)
    double.refresh_mode = gd.SERVER_ERROR
    with pytest.raises(ProviderUnavailable):
        provider.refresh(GRANT)
    double.revoke_mode = gd.INVALID_GRANT
    with pytest.raises(GrantRefused):
        provider.revoke(GRANT)
