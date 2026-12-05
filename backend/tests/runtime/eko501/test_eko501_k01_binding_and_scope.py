"""EKO-5-01 K-01 (ADR-0006 *Binding to the rep's own session* steps 1-4, *Scope*; ADR-0006-C1):
a link completes only for the session that started it, with exactly the decided scope; every
other completion is refused, stores nothing, and has what Google granted revoked.

The scenario that isolates the session binding is the same rep in a second session completing the
first session's transaction: the subject check alone would let it through. For every refusal a
whole-database snapshot shows no new or changed row but the deleted transaction. Runtime, on real
PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import urllib.parse
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import (
    LINK_REFUSED,
    LINKED,
    REDIRECT_URI,
    Links,
    complete,
    link,
    link_of,
    link_rows,
    snapshot,
    start,
    started,
    status,
    transaction_rows,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

TRANSACTION = "calendar_link_transaction"


def refused_and_nothing_stored(links: Links, before: dict[str, list[str]], response: Any) -> None:
    assert (response.status_code, response.json()) == LINK_REFUSED, response.text[:300]
    assert snapshot(links.pg, without=(TRANSACTION,)) == before
    assert transaction_rows(links.pg) == []
    assert link_rows(links.pg) == []


def test_eko501_k01_same_rep_second_session_is_refused(links: Links) -> None:
    first = links.login(REP_A, ["rep"])
    second = links.login(REP_A, ["rep"])
    assert first.session != second.session
    begun = started(start(first))
    code = links.double.issue(begun.challenge)
    before = snapshot(links.pg, without=(TRANSACTION,))

    refused = complete(second, code, begun.state)

    refused_and_nothing_stored(links, before, refused)
    assert links.double.exchanges() == []
    assert links.double.revocations() == []
    # Contrast: the same rep, the session that starts, completes.
    again = started(start(first))
    done = complete(first, links.double.issue(again.challenge), again.state)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]
    assert link_of(links.pg, REP_A) is not None
    assert links.double.revocations() == []


@pytest.mark.parametrize(
    "wrong",
    ["another-state-of-the-same-form-abcdefghijklmnopqrst", "<script>x</script>"],
    ids=["other", "markup"],
)
def test_eko501_k01_wrong_state_is_refused(links: Links, wrong: str) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge)
    before = snapshot(links.pg, without=(TRANSACTION,))

    refused = complete(rep, code, wrong)

    refused_and_nothing_stored(links, before, refused)
    assert links.double.exchanges() == []
    # Contrast: a live `state` completes.
    again = started(start(rep))
    done = complete(rep, links.double.issue(again.challenge), again.state)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]


def test_eko501_k01_edge_state_of_ten_thousand_characters_is_refused_without_500(
    links: Links,
) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge)
    refused = complete(rep, code, "s" * 10_000)
    assert refused.status_code == 422, refused.text[:300]
    assert "s" * 100 not in refused.text
    assert link_rows(links.pg) == []
    assert links.double.exchanges() == []


def test_eko501_k01_second_completion_is_refused(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge)
    first = complete(rep, code, begun.state)
    assert (first.status_code, first.json()) == (200, LINKED), first.text[:300]
    before = snapshot(links.pg)

    second = complete(rep, code, begun.state)

    assert (second.status_code, second.json()) == LINK_REFUSED
    assert snapshot(links.pg) == before
    assert len(links.double.exchanges()) == 1


def test_eko501_k01_transaction_older_than_ten_minutes_is_refused(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge)
    links.clock.advance(minutes=10, seconds=1)
    # Past the access token's lifespan: a read renews the session first, so the snapshot below
    # sees only what the completion writes.
    assert status(rep).status_code == 200
    before = snapshot(links.pg, without=(TRANSACTION,))

    refused = complete(rep, code, begun.state)

    refused_and_nothing_stored(links, before, refused)
    assert links.double.exchanges() == []
    # Contrast: 9 min 59 s old completes.
    again = started(start(rep))
    links.clock.advance(minutes=9, seconds=59)
    done = complete(rep, links.double.issue(again.challenge), again.state)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]


def test_eko501_k01_abandoned_transaction_is_purged_ten_minutes_after_creation(
    links: Links,
) -> None:
    """M-EKO-5-01-06: the worker deletes a transaction no completion consumed."""
    rep = links.login(REP_A, ["rep"])
    started(start(rep))
    links.clock.advance(minutes=9, seconds=59)
    links.worker_step()
    assert len(transaction_rows(links.pg)) == 1
    links.clock.advance(seconds=1)
    links.worker_step()
    assert transaction_rows(links.pg) == []


NEAR_TWINS = {
    "readonly-alone": f"{gd.SCOPE}.readonly",
    "events-alone": "https://www.googleapis.com/auth/calendar.events",
    "plus-events": f"{gd.SCOPE} https://www.googleapis.com/auth/calendar.events",
    "plus-openid": f"{gd.SCOPE} openid",
    "no-scope-field": None,
}


@pytest.mark.parametrize("granted", sorted(NEAR_TWINS))
def test_eko501_k01_grant_other_than_exactly_the_scope_is_refused_and_revoked(
    links: Links, granted: str
) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge, scope=NEAR_TWINS[granted], refresh_token="rt-k01")
    before = snapshot(links.pg, without=(TRANSACTION,))

    refused = complete(rep, code, begun.state)

    refused_and_nothing_stored(links, before, refused)
    assert links.double.revoked_tokens() == ["rt-k01"]


@pytest.mark.parametrize("granted", [gd.SCOPE, f"{gd.SCOPE} {gd.SCOPE}"], ids=["exact", "repeated"])
def test_eko501_k01_contrast_exactly_the_scope_is_stored_without_revocation(
    links: Links, granted: str
) -> None:
    rep = links.login(REP_A, ["rep"])
    done = link(links, rep, scope=granted)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]
    stored = link_of(links.pg, REP_A)
    assert stored is not None and stored["granted_scope"] == gd.SCOPE
    assert links.double.revocations() == []


def test_eko501_k01_authorization_request_names_exactly_the_scope(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    parts = urllib.parse.urlsplit(begun.url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == links.double.authorization_endpoint
    pairs = urllib.parse.parse_qsl(parts.query)
    names = [name for name, _ in pairs]
    assert len(names) == len(set(names)), names
    assert begun.query == {
        "response_type": "code",
        "client_id": gd.CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": gd.SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "state": begun.state,
        "code_challenge": begun.challenge,
        "code_challenge_method": "S256",
    }
    assert len(begun.challenge) == 43
    for forbidden in ("openid", "email", "profile"):
        assert forbidden not in begun.query["scope"].split()


@pytest.mark.parametrize(
    "body",
    [
        {"state": "x"},
        {"code": "x"},
        {"code": None, "state": "x"},
        {"code": "x", "state": None},
        {"code": "", "state": "x"},
        {"code": "x", "state": ""},
    ],
    ids=["no-code", "no-state", "null-code", "null-state", "empty-code", "empty-state"],
)
def test_eko501_k01_missing_input_is_422_and_the_transaction_stays_usable(
    links: Links, body: dict[str, Any]
) -> None:
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge)
    filled = {k: (begun.state if k == "state" and v == "x" else code if v == "x" else v)
              for k, v in body.items()}  # fmt: skip
    refused = rep.send("POST", "/api/calendar-link/complete", json=filled)
    assert refused.status_code == 422, refused.text[:300]
    assert len(transaction_rows(links.pg)) == 1
    done = complete(rep, code, begun.state)
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]


def test_eko501_k01_two_starts_give_two_transactions_each_completed_at_most_once(
    links: Links,
) -> None:
    rep = links.login(REP_A, ["rep"])
    one, two = started(start(rep)), started(start(rep))
    assert len(transaction_rows(links.pg)) == 2
    code_one, code_two = links.double.issue(one.challenge), links.double.issue(two.challenge)
    assert complete(rep, code_two, two.state).status_code == 200
    assert complete(rep, code_one, one.state).status_code == 200
    assert (complete(rep, code_one, one.state).status_code) == LINK_REFUSED[0]
    assert len(link_rows(links.pg)) == 1
    assert transaction_rows(links.pg) == []


def test_eko501_k01_edge_a_grant_the_database_never_stored_is_revoked(
    links: Links, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A completion whose write fails after the exchange leaves no grant behind at Google: the
    database is unavailable at the one write, and the answer is 503 with nothing stored."""
    from app.data.calendar_links import CalendarLinkStore
    from app.data.sessions import StorageUnavailable

    def unavailable(*_: object, **__: object) -> bool:
        raise StorageUnavailable

    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(begun.challenge, refresh_token="rt-k01-unstored")
    monkeypatch.setattr(CalendarLinkStore, "store", unavailable)

    failed = complete(rep, code, begun.state)

    assert failed.status_code == 503, failed.text[:300]
    assert link_rows(links.pg) == []
    assert links.double.revoked_tokens() == ["rt-k01-unstored"]


def test_eko501_k01_edge_a_grant_without_a_refresh_token_is_refused_and_revoked(
    links: Links,
) -> None:
    """Consent is requested at every link, so Google issues a refresh token; an answer without
    one leaves nothing to keep, and the access token it carried is revoked."""
    rep = links.login(REP_A, ["rep"])
    begun = started(start(rep))
    code = links.double.issue(
        begun.challenge, access_token="at-k01-alone", with_refresh_token=False
    )
    before = snapshot(links.pg, without=(TRANSACTION,))

    refused = complete(rep, code, begun.state)

    refused_and_nothing_stored(links, before, refused)
    assert links.double.revoked_tokens() == ["at-k01-alone"]
