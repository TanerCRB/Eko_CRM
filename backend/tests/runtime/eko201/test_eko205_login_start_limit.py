"""EKO-2-05 (#170, #242): open login transactions are limited per client address, a refused login
start goes to the SPA's failure page, and the session read never fails on an unencodable name.

K-01: one address holding OPEN_LOGIN_TRANSACTIONS_PER_ADDRESS_LIMIT open transactions is refused
while another address still starts a login (the contrast). K-02: the address is counted from the
last `X-Forwarded-For` element `proxy` sets, per /64 for IPv6, and stored only as a keyed digest.
K-03: a refused or failing start answers 303 to the failure page with no cookie, never a JSON
error body (#170 R-08). K-04: a token name holding a lone surrogate reads as null; a normal name is
unchanged (#242). All against real PostgreSQL, the OIDC stub and the shipped `create_app()`; the
edge half (`proxy` replacing a client's `X-Forwarded-For`) is carried on the composition surface.
"""

import base64
from datetime import datetime, timedelta
from typing import Any

import pytest

from app.core.crypto import derive_key, keyed_digest
from app.data.sessions import StorageUnavailable
from app.domain.session_policy import OPEN_LOGIN_TRANSACTIONS_PER_ADDRESS_LIMIT
from tests.runtime.eko201.conftest import (
    LOGIN_COOKIE,
    SESSION_KEY,
    AppFactory,
    FakeClock,
    set_cookies,
    transaction_count,
)
from tests.support import oidc_stub
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

FAILURE_PAGE = "/logowanie-nieudane"
LIMIT = 60
ADDRESS_A = "203.0.113.7"
ADDRESS_B = "198.51.100.1"


def key_of(app: Any, counted: str) -> str:
    return keyed_digest(app.state.auth.address_key, counted)


def plant(pg: Postgres, count: int, created_at: datetime, client_key: str | None) -> None:
    pg.rows(
        "INSERT INTO login_transaction "
        "(transaction_hash, state_hash, nonce_hash, verifier, return_to, created_at, client_key) "
        "SELECT 'planted-' || md5(%s || g::text), 's', 'n', '\\x00'::bytea, '/', %s, %s "
        "FROM generate_series(1, %s) AS g RETURNING 1",
        (str(client_key), created_at, client_key, count),
    )


def start_from(browser: Any, forwarded_for: str | None) -> Any:
    headers = {} if forwarded_for is None else {"x-forwarded-for": forwarded_for}
    return browser.send("GET", "/api/auth/login", params={"return_to": "/"}, headers=headers)


def to_identity_server(answer: Any) -> bool:
    return bool(answer.status_code == 303 and answer.headers["location"] != FAILURE_PAGE)


def to_failure_page(answer: Any) -> bool:
    return bool((answer.status_code, answer.headers.get("location")) == (303, FAILURE_PAGE))


def test_eko205_k01_the_limit_is_the_named_policy_value() -> None:
    assert OPEN_LOGIN_TRANSACTIONS_PER_ADDRESS_LIMIT == LIMIT


@pytest.mark.parametrize(
    ("planted", "accepted"), [(LIMIT - 1, True), (LIMIT, False), (LIMIT + 1, False)]
)
def test_eko205_k01_one_address_at_its_limit_is_refused(
    make_app: AppFactory,
    browser_for: Any,
    clock: FakeClock,
    pg: Postgres,
    planted: int,
    accepted: bool,
) -> None:
    app = make_app()
    plant(pg, planted, clock.now() - timedelta(minutes=1), key_of(app, ADDRESS_A))
    answer = start_from(browser_for(app), ADDRESS_A)
    if accepted:
        assert to_identity_server(answer), answer.text
        assert transaction_count(pg) == planted + 1
    else:
        assert to_failure_page(answer), answer.text
        assert set_cookies(answer) == []
        assert transaction_count(pg) == planted


def test_eko205_k01_contrast_another_address_still_starts_a_login(
    make_app: AppFactory, browser_for: Any, clock: FakeClock, pg: Postgres
) -> None:
    app = make_app()
    plant(pg, LIMIT, clock.now() - timedelta(minutes=1), key_of(app, ADDRESS_A))
    browser = browser_for(app)
    assert to_failure_page(start_from(browser, ADDRESS_A))
    answer = start_from(browser, ADDRESS_B)
    assert to_identity_server(answer), answer.text
    assert LOGIN_COOKIE in {cookie.name for cookie in set_cookies(answer)}


def test_eko205_k01_edge_expired_transactions_of_the_address_do_not_count(
    make_app: AppFactory, browser_for: Any, clock: FakeClock, pg: Postgres
) -> None:
    app = make_app()
    plant(pg, LIMIT, clock.now() - timedelta(minutes=10), key_of(app, ADDRESS_A))
    assert to_identity_server(start_from(browser_for(app), ADDRESS_A))


def test_eko205_k01_edge_rows_with_no_address_count_only_against_the_global_cap(
    make_app: AppFactory, browser_for: Any, clock: FakeClock, pg: Postgres
) -> None:
    app = make_app()
    plant(pg, LIMIT, clock.now() - timedelta(minutes=1), None)
    assert to_identity_server(start_from(browser_for(app), ADDRESS_A))


def test_eko205_k02_the_last_forwarded_element_is_the_counted_address(
    make_app: AppFactory, browser_for: Any, clock: FakeClock, pg: Postgres
) -> None:
    app = make_app()
    plant(pg, LIMIT, clock.now() - timedelta(minutes=1), key_of(app, ADDRESS_A))
    browser = browser_for(app)
    # A client-sent element first, the address `proxy` appended last.
    assert to_failure_page(start_from(browser, f"{ADDRESS_B}, {ADDRESS_A}"))
    assert to_identity_server(start_from(browser, f"{ADDRESS_A}, {ADDRESS_B}"))


def test_eko205_k02_an_ipv6_client_is_counted_per_64(
    make_app: AppFactory, browser_for: Any, clock: FakeClock, pg: Postgres
) -> None:
    app = make_app()
    plant(pg, LIMIT, clock.now() - timedelta(minutes=1), key_of(app, "2001:db8:1:2::/64"))
    browser = browser_for(app)
    assert to_failure_page(start_from(browser, "2001:db8:1:2:aaaa:bbbb:cccc:dddd"))
    assert to_identity_server(start_from(browser, "2001:db8:1:3::1"))


def test_eko205_k02_the_stored_key_is_the_keyed_digest_never_the_address(
    make_app: AppFactory, browser_for: Any, pg: Postgres
) -> None:
    app = make_app()
    assert to_identity_server(start_from(browser_for(app), ADDRESS_A))
    [row] = pg.rows("SELECT row_to_json(t)::text, client_key FROM login_transaction t")
    assert row[1] == key_of(app, ADDRESS_A)
    assert ADDRESS_A not in row[0]
    # The key is derived for this purpose from the session key, never the session key itself.
    session_key = base64.urlsafe_b64decode(SESSION_KEY)
    assert app.state.auth.address_key == derive_key(session_key, "login-start client address")
    assert app.state.auth.address_key != session_key
    assert row[1] != keyed_digest(session_key, ADDRESS_A)


def test_eko205_k02_edge_a_start_with_no_address_stores_null(
    make_app: AppFactory, browser_for: Any, pg: Postgres
) -> None:
    # The in-process client's peer is not an IP address and no header names one.
    assert to_identity_server(start_from(browser_for(make_app()), None))
    assert pg.rows("SELECT client_key FROM login_transaction") == [(None,)]


@pytest.mark.parametrize("failing", ["count_transactions_since", "count_transactions_from"])
def test_eko205_k03_unavailable_storage_at_login_start_goes_to_the_failure_page(
    make_app: AppFactory,
    browser_for: Any,
    pg: Postgres,
    monkeypatch: pytest.MonkeyPatch,
    failing: str,
) -> None:
    app = make_app()

    def unavailable(*args: Any, **kwargs: Any) -> int:
        raise StorageUnavailable

    monkeypatch.setattr(app.state.auth.store, failing, unavailable)
    answer = start_from(browser_for(app), ADDRESS_A)
    assert to_failure_page(answer), answer.text
    assert set_cookies(answer) == []
    assert answer.json() == {"location": FAILURE_PAGE}
    assert transaction_count(pg) == 0


def test_eko205_k04_a_lone_surrogate_name_reads_as_null(
    make_app: AppFactory, browser_for: Any, stub: oidc_stub.Stub
) -> None:
    stub.access_overrides = {"name": "Rep \ud800 Synthetic"}
    browser = browser_for(make_app())
    browser.login()
    answer = browser.send("GET", "/api/auth/session")
    assert answer.status_code == 200, answer.text
    assert answer.json()["name"] is None


@pytest.mark.parametrize("name", ["Synthetic Rep", "Zażółć Gęślą", "Rep \x00 Nul"])
def test_eko205_k04_contrast_an_encodable_name_is_unchanged(
    make_app: AppFactory, browser_for: Any, stub: oidc_stub.Stub, name: str
) -> None:
    stub.access_overrides = {"name": name}
    browser = browser_for(make_app())
    browser.login()
    answer = browser.send("GET", "/api/auth/session")
    assert answer.status_code == 200, answer.text
    assert answer.json()["name"] == name
