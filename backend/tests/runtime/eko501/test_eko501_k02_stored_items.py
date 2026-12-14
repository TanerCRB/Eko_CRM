"""EKO-5-01 K-02 (ADR-0006 *Token storage*, *Encryption*; ADR-0005-C1; ADR-0006-C3; Q-A2 A): a
link stores exactly the items ADR-0006 lists, the refresh token only as ciphertext, and each rep
has at most one link.

The double's token answer carries bait values (an access token, an ID token, an e-mail address, a
`sub`, a name); a `pg_dump` of the whole database holds none of them after the link, nor the
refresh token in clear. The stored ciphertext opens to that refresh token under the configured
key and not under another, which shows the dump does see stored values. Runtime, on real
PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

import threading

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko501.conftest import (
    LINK_REFUSED,
    LINKED,
    NOT_LINKED,
    OTHER_KEY,
    Links,
    complete,
    database_dump,
    link,
    link_of,
    link_rows,
    linked,
    opened,
    start,
    started,
    status_of,
    stored_token,
)

pytestmark = pytest.mark.runtime

BAIT = {
    "access_token": "bait-access-token-k02",
    "id_token": "bait.id-token.k02",
    "email": "bait-k02@example.invalid",
    "sub": "bait-google-sub-k02",
    "name": "Bait Name K02",
}
REFRESH = "bait-refresh-token-k02"
# The five items of *Token storage*, the three instants as three columns, and the record
# identifier a job names the link by (ADR-0006 *Background work*); no provider (Q-A2 A).
LINK_COLUMNS = {
    "id",
    "owner_subject",
    "token",
    "granted_scope",
    "state",
    "linked_at",
    "last_used_at",
    "lost_at",
}


def test_eko501_k02_link_stores_only_the_listed_items(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    before = database_dump(links.pg)
    assert "COPY public.calendar_link " in before
    assert link_rows(links.pg) == []

    done = link(
        links,
        rep,
        refresh_token=REFRESH,
        access_token=BAIT["access_token"],
        extra={k: v for k, v in BAIT.items() if k != "access_token"},
    )
    assert (done.status_code, done.json()) == (200, LINKED), done.text[:300]

    after = database_dump(links.pg)
    for name, value in {**BAIT, "refresh_token": REFRESH}.items():
        assert value not in after, name
    sealed = stored_token(links.pg, REP_A)
    assert sealed is not None
    assert opened(sealed, REP_A) == REFRESH
    from app.core.crypto import SealBroken

    with pytest.raises(SealBroken):
        opened(sealed, REP_A, OTHER_KEY)
    columns = {
        name
        for (name,) in links.pg.rows(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'calendar_link'"
        )
    }
    assert columns == LINK_COLUMNS
    assert not any("provider" in name for name in columns)


def test_eko501_k02_relink_replaces_the_link(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-first-k02")
    first = link_of(links.pg, REP_A)
    assert first is not None

    linked(links, rep, refresh_token="rt-second-k02")

    assert len(link_rows(links.pg)) == 1
    second = link_of(links.pg, REP_A)
    assert second is not None and second["id"] == first["id"]
    sealed = stored_token(links.pg, REP_A)
    assert sealed is not None and opened(sealed, REP_A) == "rt-second-k02"


def test_eko501_k02_concurrent_completions_leave_one_link(links: Links) -> None:
    one, two = links.login(REP_A, ["rep"]), links.login(REP_A, ["rep"])
    begun_one, begun_two = started(start(one)), started(start(two))
    code_one = links.double.issue(begun_one.challenge, refresh_token="rt-one")
    code_two = links.double.issue(begun_two.challenge, refresh_token="rt-two")
    answers: list[httpx.Response] = []
    barrier = threading.Barrier(2)

    def run(browser: Browser, code: str, state: str) -> None:
        barrier.wait()
        answers.append(complete(browser, code, state))

    threads = [
        threading.Thread(target=run, args=(one, code_one, begun_one.state)),
        threading.Thread(target=run, args=(two, code_two, begun_two.state)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(a.status_code for a in answers) == [200, 200], [a.text for a in answers]
    assert len(link_rows(links.pg)) == 1
    sealed = stored_token(links.pg, REP_A)
    assert sealed is not None and opened(sealed, REP_A) in {"rt-one", "rt-two"}


def test_eko501_k02_edge_refused_relink_leaves_the_link_byte_equal(links: Links) -> None:
    rep = links.login(REP_A, ["rep"])
    linked(links, rep)
    before = link_rows(links.pg)
    begun = started(start(rep))
    refused = complete(rep, links.double.issue(begun.challenge), "not-the-state-of-any-link")
    assert (refused.status_code, refused.json()) == LINK_REFUSED
    wrong_scope = link(links, rep, scope="https://www.googleapis.com/auth/calendar.events")
    assert (wrong_scope.status_code, wrong_scope.json()) == LINK_REFUSED
    assert link_rows(links.pg) == before


def test_eko501_k02_edge_another_key_loses_access_and_keeps_the_token(links: Links) -> None:
    """ADR-0006-C3: with another key value the check makes the link "access lost" and keeps the
    token; with the original value back, the link works again."""
    rep = links.login(REP_A, ["rep"])
    linked(links, rep, refresh_token="rt-key-k02")
    sealed = stored_token(links.pg, REP_A)
    links.clock.advance(minutes=2)
    links.double.forget()

    links.worker_step(key=OTHER_KEY)

    assert status_of(rep) == {"status": "access_lost"}
    assert stored_token(links.pg, REP_A) == sealed
    assert links.double.refreshes() == []

    links.clock.advance(minutes=2)
    links.worker_step()

    # EKO-5-03 (Q-A4 A): the status read also reports the instant of the poll that completed.
    read_at = links.clock.now().isoformat().replace("+00:00", "Z")
    assert status_of(rep) == {**LINKED, "last_read_at": read_at}
    assert stored_token(links.pg, REP_A) == sealed
    assert status_of(rep) != NOT_LINKED
