"""EKO-5-05 carriers: EKO-5-03's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's, the Google
test double, the worker's visit-job pass and its calendar poll), bound here by name, with the
worker's relink comparison on the test's clock, the double's account model (C-11 A on #379: a
relink of the same Google account under a new grant reaches the same calendar), and the two ways
access is lost (a refused refresh at the worker's poll, and an unlink). Every value is synthetic
(ADR-0005).

The comparison is the worker's own (`app.services.calendar_relink`), built as `app/worker.py`
builds it, on the application's database, provider and token key; before it exists the pass does
nothing, the link stays held, and the tests fail on their own assertions.
"""

import importlib.util
import json
from typing import Any

import httpx

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko501 import conftest as eko501
from tests.runtime.eko501.conftest import link_of
from tests.runtime.eko502 import conftest as eko502
from tests.runtime.eko502.conftest import ENVIRONMENT, Mirror
from tests.runtime.eko503 import conftest as eko503
from tests.support import google_double as gd

pg = eko503.pg
clean = eko503.clean
stub = eko503.stub
clock = eko503.clock
make_app = eko503.make_app
browser_for = eko503.browser_for
clean_customers = eko503.clean_customers
clean_links = eko503.clean_links
double = eko503.double
mirror = eko503.mirror

HELD = {"status": "held"}
LINKED = {"status": "linked"}
LOSSES = ("refused-refresh", "unlink")


def comparisons(mirror: Mirror, provider: Any = None) -> Any:
    """The worker's relink comparison, as `app/worker.py` builds it; None before it exists."""
    if importlib.util.find_spec("app.services.calendar_relink") is None:
        return None
    from app.data.calendar_events import CalendarEventStore
    from app.data.calendar_links import CalendarLinkStore
    from app.services.calendar_relink import LinkComparisons

    database = mirror.app.state.database
    return LinkComparisons(
        CalendarLinkStore(database),
        CalendarEventStore(database, ENVIRONMENT),
        provider if provider is not None else mirror.app.state.calendar_provider,
        eko502.sealer(),
        ENVIRONMENT,
    )


def compare(mirror: Mirror, provider: Any = None) -> float | None:
    """One pass of the worker's relink comparison at the test's instant; None before it exists."""
    runner = comparisons(mirror, provider)
    if runner is None:
        return None
    wait: float = runner.run_once(mirror.clock.now())
    return wait


def link_answer(mirror: Mirror, browser: Browser, grant: str, account: str) -> httpx.Response:
    """A whole link through the API under the grant `grant`, reaching `account`'s calendar."""
    begun = eko501.started(eko501.start(browser))
    code = mirror.double.issue(begun.challenge, refresh_token=grant, account=account)
    return eko501.complete(browser, code, begun.state)


def first_link(mirror: Mirror, browser: Browser, grant: str) -> None:
    """A first link: the grant is its own account (the double's default)."""
    answer = link_answer(mirror, browser, grant, grant)
    assert (answer.status_code, answer.json()) == (200, LINKED), answer.text[:300]


def lose(mirror: Mirror, browser: Browser, owner: str, loss: str) -> None:
    """Access lost: a refresh refused as an invalid grant at the worker's poll (expiry and
    revocation look alike, K-01 *Edges*), or an unlink whose revocation Google confirmed."""
    if loss == "refused-refresh":
        mirror.double.refresh_mode = gd.INVALID_GRANT
        mirror.clock.advance(minutes=2)
        eko503.poll(mirror)
        mirror.double.refresh_mode = gd.ACCEPT
        found = link_of(mirror.pg, owner)
        assert found is not None and found["state"] == "access_lost", found
    elif loss == "unlink":
        mirror.double.revoke_mode = gd.ACCEPT
        assert eko501.unlink(browser).status_code == 200
        assert link_of(mirror.pg, owner) is None
    else:
        raise AssertionError(loss)


def relinked(mirror: Mirror, browser: Browser, grant: str, account: str) -> None:
    """A relink the completion answers "held", then the worker's comparison."""
    answer = link_answer(mirror, browser, grant, account)
    assert (answer.status_code, answer.json()) == (200, HELD), answer.text[:300]
    compare(mirror)


def link_state(mirror: Mirror, owner: str) -> str | None:
    found = link_of(mirror.pg, owner)
    return None if found is None else str(found["state"])


def comparison_jobs(mirror: Mirror) -> list[dict[str, Any]]:
    rows = mirror.pg.rows(
        "SELECT to_jsonb(j)::text FROM background_job j WHERE kind = 'compare_link' ORDER BY id"
    )
    return [json.loads(row[0]) for row in rows]


def operations(calendar: gd.Calendar, grant: str | None = None) -> list[str]:
    """The Calendar requests in the order they crossed the wire, of one grant when named."""
    return [r.operation for r in calendar.all() if grant is None or r.grant == grant]


def strip_environment_key(mirror: Mirror, grant: str, event_id: str) -> None:
    """The event as written before the environment key existed: the filtered list no longer
    finds it, a direct read still does."""
    stored = mirror.calendar.of(grant)[event_id]
    private = dict((stored.body.get("extendedProperties") or {}).get("private") or {})
    private.pop(eko503.ENVIRONMENT_KEY, None)
    stored.body["extendedProperties"] = {"private": private}
