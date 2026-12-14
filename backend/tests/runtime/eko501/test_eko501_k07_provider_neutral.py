"""EKO-5-01 K-07, runtime half (the draft addendum's section 1, ADR-0006-C28, C29; C-1 A): link,
status, unlink and the worker's check run end to end against a second, fake provider injected in
the tests' own wiring, with no outbound connection; and no request names a provider.

Since EKO-5-03 (Q-7 A) the worker's check is its calendar poll: a refresh, then a list of the
calendar, so the fake also sees `list_events`, and the status read reports the poll's instant
(Q-A4 A).

The fake (`tests/support/fake_calendar_provider.py`) replaces the application's provider object
after `create_app()`, as `main.py` would hand one inward; a service that built the Google adapter
itself would reach the network instead. Every session is made before the outbound recorder is
installed, so the only connections it could see are the application's. Runtime, on real
PostgreSQL 18 and the OIDC stub; every value is synthetic.
"""

import socket
import urllib.parse
from collections.abc import Callable
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import (
    COMPLETE,
    LINK,
    LINKED,
    NOT_LINKED,
    START,
    Links,
    complete,
    link_of,
    start,
    started,
    status_of,
    unlink,
)
from tests.support.fake_calendar_provider import FAKE_SCOPES, FakeProvider

pytestmark = pytest.mark.runtime


def record_connections(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    addresses: list[Any] = []

    def recorder(real: Callable[..., Any]) -> Callable[..., Any]:
        def recorded(sock: socket.socket, address: Any, *rest: Any) -> Any:
            addresses.append(address)
            return real(sock, address, *rest)

        return recorded

    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, recorder(getattr(socket.socket, name)))
    return addresses


def test_eko501_k07_services_run_against_a_fake_provider(
    links: Links, monkeypatch: pytest.MonkeyPatch
) -> None:
    rep = links.login(REP_A, ["rep"])
    fake = FakeProvider()
    links.app.state.calendar_provider = fake
    addresses = record_connections(monkeypatch)

    url = started(start(rep)).url
    assert url.startswith("https://calendar-provider.invalid/authorize?")
    state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["state"]
    done = complete(rep, fake.issue(), state)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]
    stored = link_of(links.pg, REP_A)
    assert stored is not None and stored["granted_scope"] == " ".join(sorted(FAKE_SCOPES))
    assert status_of(rep) == LINKED
    links.clock.advance(minutes=2)
    links.worker_step(provider=fake)
    read_at = links.clock.now().isoformat().replace("+00:00", "Z")
    assert status_of(rep) == {**LINKED, "last_read_at": read_at}
    assert unlink(rep).status_code == 200
    assert status_of(rep) == NOT_LINKED

    assert addresses == []
    assert fake.calls == ["consent_url", "exchange", "refresh", "list_events", "revoke"]
    assert fake.event_calls() == ["list_events"]
    assert links.double.requests() == []


@pytest.mark.parametrize("value", ["google", "fake", ""])
def test_eko501_k07_request_naming_a_provider_is_refused(links: Links, value: str) -> None:
    rep = links.login(REP_A, ["rep"])
    named = {"provider": value}
    answers = {
        "start-body": rep.send("POST", START, json=named),
        "start-query": rep.send("POST", START, params=named, json={}),
        "complete-body": rep.send("POST", COMPLETE, json={"code": "c", "state": "s", **named}),
        "status-query": rep.send("GET", LINK, params=named),
        "unlink-query": rep.send("DELETE", LINK, params=named),
    }
    for case, response in answers.items():
        assert response.status_code == 422, (case, response.text[:300])
        assert response.json()["detail"][0]["type"] == "extra_forbidden", case
    assert links.double.requests() == []
    # Contrast: a request that names no provider proceeds.
    begun = started(start(rep))
    done = complete(rep, links.double.issue(begun.challenge), begun.state)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]
