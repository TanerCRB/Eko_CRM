"""EKO-5-01 K-07, the Google adapter's event operations (G-5 A; the Story's "no visit is sent to
Google and no Google event is read, created, changed or deleted by this task"): the interface
declares create, update, delete, read and list, and the Google adapter sends nothing for any of
them; EKO-5-02 and EKO-5-03 fill them in. Against the Google test double on a local port; every
value is synthetic.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.support import google_double as gd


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
        ),
    )


def content() -> Any:
    from app.integrations.calendar import EventContent

    return EventContent(
        title="Wizyta",
        description="",
        location=None,
        starts_at=datetime(2026, 12, 10, 9, 0, tzinfo=UTC),
        ends_at=datetime(2026, 12, 10, 10, 0, tzinfo=UTC),
        marker="env-marker",
    )


OPERATIONS: dict[str, Callable[[Any], object]] = {
    "create_event": lambda p: p.create_event("rt", "ev1", content()),
    "update_event": lambda p: p.update_event("rt", "ev1", content(), "v1"),
    "delete_event": lambda p: p.delete_event("rt", "ev1"),
    "read_event": lambda p: p.read_event("rt", "ev1"),
    "list_events": lambda p: p.list_events(
        "rt", "env-marker", ends_after=datetime(2026, 12, 9, 9, 0, tzinfo=UTC)
    ),
}


# EKO-5-02 implements create, update, delete and read (C-1 A; D-5 on #329); their behaviour on
# the wire is proven by `tests/unit/test_eko502_c36_provider_outcomes.py` and
# `tests/runtime/eko502/`. EKO-5-03 fills in the list, the last one (its Definition of done; the
# wire in `tests/unit/test_eko503_k02_adapter_tells_an_all_day_event.py`).
UNFILLED: tuple[str, ...] = ()
FILLED = tuple(sorted(set(OPERATIONS) - set(UNFILLED)))


def test_eko501_k07_google_adapter_event_operations_send_nothing(double: gd.Double) -> None:
    """Rewritten by EKO-5-03: no event operation is left unfilled, so none answers
    `NotImplementedError`; each is held to the filled-in operation's test below."""
    assert UNFILLED == ()
    assert FILLED == tuple(sorted(OPERATIONS))
    assert double.requests() == []


@pytest.mark.parametrize("operation", FILLED)
def test_eko501_k07_eko502_fills_in_the_event_operation(double: gd.Double, operation: str) -> None:
    """Each filled-in operation is now implemented: it reaches the provider (a refresh first) and
    raises no `NotImplementedError`; a refused refresh stops it before any Calendar request."""
    from app.integrations.calendar import GrantRefused

    provider = adapter(double)
    double.refresh_mode = gd.INVALID_GRANT
    with pytest.raises(GrantRefused):
        OPERATIONS[operation](provider)
    assert [r.form.get("refresh_token") for r in double.refreshes()] == ["rt"]
    assert double.calendar.all() == []


def test_eko501_k07_contrast_the_adapter_reaches_the_double(double: gd.Double) -> None:
    provider = adapter(double)
    provider.refresh("rt-contrast")
    assert [r.form.get("refresh_token") for r in double.refreshes()] == ["rt-contrast"]
