"""EKO-5-07 K-04 (ADR-0006 *Logging*; ADR-0005 *What may appear in logs*; C-3 A): the worker's log
line for a `403 accessNotConfigured` names the reason; it still logs no Google message, body or
customer value, and a reason outside the adapter's known list is still logged as `unrecognised`.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is
synthetic, the planted markers included.
"""

import logging

import pytest

from tests.runtime.eko301.conftest import REP_A
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko502.conftest import Mirror, make_customer, plan
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT = "rt-eko507-k04-rep-a"
MARK = "mk4x507"
ERROR_TEXT = f"google-says-{MARK}"
NAME = f"Ferma {MARK}name"
STREET = f"ul. {MARK}street 4"
TOWN = f"{MARK}town"


def logged_after_one_answer(
    mirror: Mirror, caplog: pytest.LogCaptureFixture, mode: str
) -> list[logging.LogRecord]:
    every_logger_at_debug(caplog)
    rep = mirror.login(REP_A, ["rep"])
    mirror.link(rep, GRANT)
    mirror.double.error_description = ERROR_TEXT
    mirror.calendar.modes["insert"] = mode
    plan(rep, make_customer(rep, NAME, street=STREET, town=TOWN))
    caplog.clear()
    mirror.run()
    assert mirror.calendar.all("insert"), "the answer was given"
    return list(caplog.records)


def text_of(records: list[logging.LogRecord]) -> str:
    formatter = logging.Formatter("%(name)s %(levelname)s %(message)s")
    return "\n".join(formatter.format(r) + " " + repr(vars(r)) for r in records)


def test_eko507_k04_log_names_the_reason_and_no_message(
    mirror: Mirror, caplog: pytest.LogCaptureFixture
) -> None:
    records = logged_after_one_answer(mirror, caplog, gd.ACCESS_NOT_CONFIGURED)
    app = [r.getMessage() for r in records if r.name.startswith("app.")]
    assert any("status 403, reason accessNotConfigured" in m for m in app), app
    assert not any("unrecognised" in m for m in app), app
    logged = text_of(records)
    for value in (ERROR_TEXT, MARK, NAME, STREET, TOWN):
        assert value not in logged, value


@pytest.mark.parametrize(
    ("mode", "received"),
    [
        (gd.UNKNOWN_REASON_403, gd.UNKNOWN_REASON),
        (gd.ACCESS_NOT_CONFIGURED_CASE, "AccessNotConfigured"),
    ],
)
def test_eko507_k04_contrast_a_reason_outside_the_list_is_unrecognised(
    mirror: Mirror, caplog: pytest.LogCaptureFixture, mode: str, received: str
) -> None:
    records = logged_after_one_answer(mirror, caplog, mode)
    app = [r.getMessage() for r in records if r.name.startswith("app.")]
    assert any("status 403, reason unrecognised" in m for m in app), app
    logged = text_of(records)
    assert received not in logged
    assert ERROR_TEXT not in logged
