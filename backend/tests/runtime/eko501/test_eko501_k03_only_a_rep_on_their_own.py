"""EKO-5-01 K-03 (ADR-0006 *Who links*; the draft addendum's C30, Q-A6 A; Q-G3 A; C-3 A): only a
`rep` acts on a link, only on their own, and another rep's link is indistinguishable from none.

An administrator-only caller is refused by the CRM gate already (capabilities row 39); the narrow
case is a `manager`-only caller, who passes that gate and lacks `rep`. The status read is scoped
to the caller's subject from the session: with exactly one link in the database (A's), B's read
is the one that would see it otherwise. Runtime, on real PostgreSQL 18, the OIDC stub and the
Google test double; every value is synthetic.
"""

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import ADMINISTRATOR, MANAGER, REP_A, REP_AND_MANAGER, REP_B
from tests.runtime.eko501.conftest import (
    COMPLETE,
    LINK,
    LINKED,
    NOT_LINKED,
    NOT_PERMITTED,
    START,
    Links,
    answer,
    complete,
    link_of,
    link_rows,
    linked,
    start,
    status,
    status_of,
    transaction_rows,
    unlink,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime


def test_eko501_k03_status_is_byte_equal_whatever_another_rep_holds(links: Links) -> None:
    rep_a, rep_b = links.login(REP_A, ["rep"]), links.login(REP_B, ["rep"])
    with_none = answer(status(rep_b))
    assert with_none[0] == 200

    linked(links, rep_a)
    assert len(link_rows(links.pg)) == 1
    with_working = answer(status(rep_b))

    links.double.refresh_mode = gd.INVALID_GRANT
    links.clock.advance(minutes=2)
    links.worker_step()
    assert status_of(rep_a) == {"status": "access_lost"}
    with_lost = answer(status(rep_b))

    assert with_none == with_working == with_lost
    assert status_of(rep_b) == NOT_LINKED
    # Contrast: when B links, B's own answer changes.
    links.double.refresh_mode = gd.ACCEPT
    linked(links, rep_b)
    assert answer(status(rep_b)) != with_none
    assert status_of(rep_b) == LINKED


def test_eko501_k03_unlink_touches_only_the_callers_link(links: Links) -> None:
    rep_a, rep_b = links.login(REP_A, ["rep"]), links.login(REP_B, ["rep"])
    linked(links, rep_a)
    before = link_rows(links.pg)
    links.double.forget()

    gone = unlink(rep_b)

    assert gone.status_code == 200, gone.text[:300]
    assert link_rows(links.pg) == before
    assert links.double.revocations() == []
    assert status_of(rep_a) == LINKED


def refused_on_all_four(links: Links, browser: Browser) -> None:
    for response in (
        start(browser),
        complete(browser, "code-k03", "state-k03"),
        unlink(browser),
        status(browser),
    ):
        assert (response.status_code, response.json()) == NOT_PERMITTED, response.request.url
    assert link_rows(links.pg) == []
    assert transaction_rows(links.pg) == []
    assert links.double.requests() == []


def test_eko501_k03_manager_only_is_refused(links: Links) -> None:
    refused_on_all_four(links, links.login(MANAGER, ["manager"]))
    # Contrast: the same requests from a `rep`+`manager` caller link its own calendar.
    both = links.login(REP_AND_MANAGER, ["rep", "manager"])
    assert status_of(both) == NOT_LINKED
    linked(links, both)
    assert link_of(links.pg, REP_AND_MANAGER) is not None
    assert link_of(links.pg, MANAGER) is None


def test_eko501_k03_administrator_only_is_refused(links: Links) -> None:
    refused_on_all_four(links, links.login(ADMINISTRATOR, ["administrator"]))


@pytest.mark.parametrize("name", ["subject", "owner_subject", "owner"])
def test_eko501_k03_no_operation_takes_a_subject(links: Links, name: str) -> None:
    rep = links.login(REP_A, ["rep"])
    named = {name: REP_B}
    answers = {
        "start-body": rep.send("POST", START, json=named),
        "start-query": rep.send("POST", START, params=named, json={}),
        "complete-body": rep.send("POST", COMPLETE, json={"code": "c", "state": "s", **named}),
        "complete-query": rep.send(
            "POST", COMPLETE, params=named, json={"code": "c", "state": "s"}
        ),
        "status-query": rep.send("GET", LINK, params=named),
        "unlink-query": rep.send("DELETE", LINK, params=named),
    }
    for case, response in answers.items():
        assert response.status_code == 422, (case, response.text[:300])
        assert response.json()["detail"][0]["type"] == "extra_forbidden", case
    assert link_rows(links.pg) == []
    assert transaction_rows(links.pg) == []
    # Contrast: the same requests with no subject proceed.
    assert start(rep).status_code == 200
    assert status(rep).status_code == 200
