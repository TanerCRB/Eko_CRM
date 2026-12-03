"""EKO-4-04 K-05, the contract half (ADR-0005-C26 of the EKO-4-04 addendum; ADR-0001 Constraint 3):
the action and status-change answers carry exactly the keys pinned in
`tests/support/frontend_contract.py`, none of them a staff subject; the status values are the four
of the glossary; and no request body of an action operation has a field for Overdue, an owner, an
author, a mark or a time. Read from the OpenAPI document `create_app()` builds in-process.
"""

from typing import Any

import pytest

from tests.support.api_surface import real_app
from tests.support.frontend_contract import (
    ACTION_KEYS,
    ACTION_STATUS_CHANGE_KEYS,
    ACTION_STATUSES,
)

SERVER_SET = {"overdue", "owner_subject", "author_subject", "status", "by_manager", "created_at"}


@pytest.fixture(scope="module")
def schemas() -> dict[str, Any]:
    found: dict[str, Any] = real_app().openapi()["components"]["schemas"]
    return found


def test_k05_the_action_answer_has_exactly_the_pinned_keys(schemas: dict[str, Any]) -> None:
    action = schemas["ActionOut"]
    assert set(action["properties"]) == ACTION_KEYS
    assert set(action["required"]) == ACTION_KEYS
    assert action["properties"]["overdue"]["type"] == "boolean"
    assert action["properties"]["status"]["enum"] == list(ACTION_STATUSES)


def test_k05_the_status_change_answer_has_exactly_the_pinned_keys(schemas: dict[str, Any]) -> None:
    change = schemas["ActionStatusChangeOut"]
    assert set(change["properties"]) == ACTION_STATUS_CHANGE_KEYS
    assert set(change["required"]) == ACTION_STATUS_CHANGE_KEYS
    for key in ("from_status", "to_status"):
        assert change["properties"][key]["enum"] == list(ACTION_STATUSES)


def test_k05_no_action_answer_carries_a_staff_subject() -> None:
    for key in ACTION_KEYS | ACTION_STATUS_CHANGE_KEYS:
        assert "subject" not in key


def test_k05_the_status_request_takes_exactly_the_glossary_values(schemas: dict[str, Any]) -> None:
    status = schemas["ActionStatusIn"]
    assert set(status["properties"]) == {"status"}
    assert status["properties"]["status"]["enum"] == list(ACTION_STATUSES)


@pytest.mark.parametrize("request_model", ["ActionCreate", "ActionEdit", "ActionStatusIn"])
def test_k05_no_request_body_names_a_value_the_server_sets(
    schemas: dict[str, Any], request_model: str
) -> None:
    schema = schemas[request_model]
    assert schema.get("additionalProperties") is False
    named = set(schema["properties"]) - ({"status"} if request_model == "ActionStatusIn" else set())
    assert named & SERVER_SET == set()
