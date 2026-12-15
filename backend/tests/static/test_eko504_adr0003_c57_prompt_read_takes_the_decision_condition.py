"""EKO-5-04, ADR-0003-C57 static half (the EKO-5-04 addendum, Q-A3 A, Q-A4 A): the prompt read and
the two decisions take the caller's own-records scope, typed `OwnedBy`, never a visibility scope,
and the service builds it, with the customer condition, from the one function that demands `rep`;
the prompt read is the decision's write condition, never the visibility scope. The behavioural
half is K-05 under `tests/runtime/eko504/`.
"""

import ast

from tests.static.test_eko402_adr0003_c44_a_change_takes_the_own_scope import scope_annotations
from tests.support.repo import REPO_ROOT

VISITS = "backend/app/data/visits.py"
SERVICE = "backend/app/services/visits.py"
STORE_FUNCTIONS = ("find_awaiting_decision", "decide_reschedule", "decide_cancel")
SERVICE_FUNCTIONS = ("list_awaiting_decision", "decide_reschedule_visit", "decide_cancel_visit")


def called_names(source: str, function: str) -> set[str]:
    """The names a top-level function of `source` calls directly."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == function:
            return {
                call.func.id
                for call in ast.walk(node)
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
            }
    raise AssertionError(f"{function} not found")


def test_c57_the_store_functions_take_the_own_records_scope() -> None:
    annotations = scope_annotations((REPO_ROOT / VISITS).read_text(encoding="utf-8"))
    assert {name: annotations.get(name) for name in STORE_FUNCTIONS} == dict.fromkeys(
        STORE_FUNCTIONS, "OwnedBy"
    )


def test_c57_the_service_builds_the_decision_condition_from_the_rep_requirement() -> None:
    source = (REPO_ROOT / SERVICE).read_text(encoding="utf-8")
    for name in SERVICE_FUNCTIONS:
        called = called_names(source, name)
        assert {"visit_change_scope", "visit_customer_condition"} <= called, (name, called)
        assert "visibility_scope" not in called, name


def test_c57_contrast_a_prompt_read_under_the_visibility_scope_is_found() -> None:
    planted = (
        "def list_awaiting_decision(store, caller, clock):\n"
        "    return store.find_awaiting_decision(visibility_scope(caller), None)\n"
    )
    called = called_names(planted, "list_awaiting_decision")
    assert "visibility_scope" in called
    assert "visit_change_scope" not in called
