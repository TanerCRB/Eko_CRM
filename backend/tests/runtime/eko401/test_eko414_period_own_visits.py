"""EKO-4-14 (Issue #276): the period read's `own=true` narrows the caller's visible visits to those
it owns, for My day of a caller holding both `rep` and `manager`; it never widens a scope, and
without it the answer is as before. Synthetic values only (ADR-0005).
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_AND_MANAGER, REP_B, Crm
from tests.runtime.eko401.conftest import (
    PERIOD,
    customer,
    ids,
    planned_id,
    plant_visit,
    visit_body,
)
from tests.support.pg_instance import Postgres

pytestmark = pytest.mark.runtime

DAY = "2026-11-30"
STARTS, ENDS = datetime(2026, 11, 30, 12, tzinfo=UTC), datetime(2026, 11, 30, 13, tzinfo=UTC)


def day_of(browser: Browser, **params: Any) -> list[str]:
    return ids(browser.send("GET", PERIOD, params={"first": DAY, "last": DAY, **params}))


def test_276_rep_and_manager_gets_only_its_own_visits(crm: Crm) -> None:
    rep_a, both = crm.login(REP_A, ["rep"]), crm.login(REP_AND_MANAGER, ["rep", "manager"])
    others = planned_id(rep_a, visit_body(customer(rep_a, "Ferma A")))
    own = planned_id(both, visit_body(customer(both, "Ferma Wspolna")))

    assert day_of(both, own="true") == [own]
    # Contrast: without the parameter, or with it false, every visible visit as before.
    assert set(day_of(both)) == set(day_of(both, own="false")) == {others, own}


def test_276_own_is_the_visits_owner_not_its_customers_and_never_widens(
    crm: Crm, pg: Postgres
) -> None:
    rep_a, rep_b = crm.login(REP_A, ["rep"]), crm.login(REP_B, ["rep"])
    farm = customer(rep_a, "Ferma A")
    own = planned_id(rep_a, visit_body(farm))
    foreign = plant_visit(pg, REP_B, farm, STARTS, ENDS)

    assert day_of(rep_a) == [own, foreign]
    assert day_of(rep_a, own="true") == [own]
    assert day_of(rep_b, own="true") == [foreign]


def test_276_a_manager_alone_owns_none_and_a_malformed_value_is_refused(crm: Crm) -> None:
    rep_a, manager = crm.login(REP_A, ["rep"]), crm.login(MANAGER, ["manager"])
    visit = planned_id(rep_a, visit_body(customer(rep_a, "Ferma A")))

    assert day_of(manager) == [visit]
    assert day_of(manager, own="true") == []
    refused = manager.send("GET", PERIOD, params={"first": DAY, "last": DAY, "own": "maybe"})
    assert refused.status_code == 422
    assert "maybe" not in refused.text
