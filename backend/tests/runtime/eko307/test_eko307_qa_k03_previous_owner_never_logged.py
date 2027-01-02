"""EKO-3-07 K-03, QA contrast (ADR-0005 *What may appear in logs*; K-03: no log line contains a
mark's `from_owner_subject`): a reassignment back to the previous owner names that owner in its
body, and no log line, at DEBUG, carries it.

The K-03 log test never sends a request whose body holds a mark's previous owner: its successful
bodies name B, C and D, and every body naming a sentinel is refused before the handler. So a
handler that logged its accepted body passed it. Here X moves from A to B, which marks its future
visits with A, then back to A; the contrast scan finds A in a line the test itself writes, so the
scan is not empty. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import logging

import pytest

from tests.runtime.eko201.conftest import FakeClock
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B, Crm
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko304.test_eko304_k06_literal_input_no_echo import (
    backend_records,
    logged_text,
)
from tests.runtime.eko307.conftest import (
    NOW,
    moved,
    plant_holdings,
    plant_record,
    reassign,
    removals,
)

pytestmark = pytest.mark.runtime


def test_k03_qa_a_reassignment_back_to_the_previous_owner_logs_no_previous_owner(
    crm: Crm, clock: FakeClock, caplog: pytest.LogCaptureFixture
) -> None:
    assert clock.at == NOW
    crm.login(REP_A, ["rep"])
    crm.login(REP_B, ["rep"])
    manager = crm.login(MANAGER, ["manager"])
    x = plant_holdings(crm.pg, REP_A, "Gospodarstwo QA K03 Log", NOW)
    for visit_id in x.future:
        plant_record(crm.pg, visit_id, REP_A)
    every_logger_at_debug(caplog)
    moved(reassign(manager, [x.customer], REP_B))
    assert REP_A in removals(crm.pg).values()
    moved(reassign(manager, [x.customer], REP_A))
    assert backend_records(caplog.records), "no backend record: the capture would be vacuous"
    assert REP_A not in logged_text(caplog.records)
    # Contrast: the scan finds the previous owner in a line the test itself writes.
    logging.getLogger("app.eko307_probe").debug("probe %s", REP_A)
    assert REP_A in logged_text(caplog.records)
