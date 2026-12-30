"""#255 (ADR-0003-C38, C40): a create or an edit refused for a taken NIP reads the reference on the
connection it already holds. With no further connection to be had after the refusal, a caller
holding `manager` still gets 409 with the stored customer's identifier and a rep the same 409
without it; nothing is stored.

Runtime, on real PostgreSQL 18 and the OIDC stub; every value is synthetic.
"""

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import (
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    Crm,
    create,
    created_id,
    customer_url,
)
from tests.runtime.eko303.conftest import NIP_TAKEN, body
from tests.runtime.eko307.conftest import snapshot
from tests.runtime.eko412.conftest import saturated_after_refusal
from tests.support import eko302_nip as nips

pytestmark = pytest.mark.runtime

NAME = "Gospodarstwo 412 nowe"


def send(browser: Browser, operation: str, own: str, nip: str) -> httpx.Response:
    if operation == "create":
        return create(browser, body(NAME, nip))
    return browser.send("PUT", customer_url(own), json=body(NAME, nip))


@pytest.mark.parametrize("operation", ["create", "edit"])
@pytest.mark.parametrize(
    ("subject", "roles", "referenced"),
    [
        pytest.param(REP_AND_MANAGER, ["rep", "manager"], True, id="manager"),
        pytest.param(REP_B, ["rep"], False, id="rep"),
    ],
)
def test_255_the_refusal_is_answered_with_no_further_connection(
    crm: Crm, operation: str, subject: str, roles: list[str], referenced: bool
) -> None:
    nip = nips.valid_nip(41201)
    held = created_id(crm.login(REP_A, ["rep"]), body("Gospodarstwo 412", nip))
    caller = crm.login(subject, roles)
    own = created_id(caller, body("Gospodarstwo 412 wlasne", None))
    before = snapshot(crm.pg)

    with saturated_after_refusal(crm) as pool:
        answered = send(caller, operation, own, nip)

    assert pool.refused == 1
    assert answered.status_code == 409, answered.text
    assert answered.json() == ({**NIP_TAKEN, "existing_customer_id": held} if referenced
                               else NIP_TAKEN)  # fmt: skip
    assert pool.checkouts == 0
    assert snapshot(crm.pg) == before
    # The connection went back usable: the next request of the same caller is served.
    assert caller.send("GET", customer_url(own)).status_code == 200
