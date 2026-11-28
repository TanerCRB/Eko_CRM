"""EKO-4-02, the visit change joins the build-time body bound (ADR-0003 gate-2 rules of 2026-11-17,
"The application refuses to build when the largest valid request body is larger than the limit";
the impact map: "the largest-valid-body build check must cover the new request model"): the
largest edit or reschedule body whose every field sits at its raw cap, each character an astral one
escaped as two `\\uXXXX`, fits `LARGEST_VISIT_BODY`, which `create_app()` checks against the limit
(`tests/unit/test_eko401_k03_visit_body_bound.py`). Both change bodies are the create body without
its customer, so the create's bound covers them; this test fails if a change field outgrows it.
"""

import json
from typing import Any

from app.api.visits import LARGEST_VISIT_BODY, VisitChange, VisitTimes
from app.domain import visits as rules
from tests.unit.test_eko401_k03_visit_body_bound import ASTRAL, escaped_keys


def largest_change() -> dict[str, Any]:
    at = {"date": "2026-11-30", "time": "10:00"}
    return {"start": at, "end": at, "own_address": ASTRAL * rules.OWN_ADDRESS_RAW_LIMIT}


def test_k02_edge_the_largest_change_body_fits_the_visit_bound() -> None:
    encoded = escaped_keys(json.dumps(largest_change()).encode("ascii"))
    assert len(encoded) > 12 * rules.OWN_ADDRESS_RAW_LIMIT
    assert len(encoded) <= LARGEST_VISIT_BODY, (len(encoded), LARGEST_VISIT_BODY)


def test_k02_edge_the_change_bodies_hold_no_field_the_create_bound_does_not_count() -> None:
    counted = {"customer_id", "start", "end", "own_address"}
    assert set(VisitChange.model_fields) <= counted
    assert set(VisitTimes.model_fields) == {"start", "end"}
