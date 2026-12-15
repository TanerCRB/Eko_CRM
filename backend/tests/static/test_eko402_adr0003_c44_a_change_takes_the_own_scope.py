"""EKO-4-02, ADR-0003-C44 static half (the ADR-0003 addendum of 2026-11-28, first rule; C35, C36):
every visit store function that changes a visit takes the caller's own-records scope, typed
`OwnedBy`, never a visibility scope, so no all-records caller can reach a change of another
owner's visit through the store; the scope is built only in `backend/app/domain/ownership.py`; and
the service takes it from the one function that demands `rep`. The behavioural half is K-04 under
`tests/runtime/eko402/`.
"""

import ast

from tests.static.test_eko301_adr0003_c35_owned_tables_scoped import app_sources
from tests.support import ownership_checks as oc
from tests.support.repo import REPO_ROOT

VISITS = "backend/app/data/visits.py"
SERVICE = "backend/app/services/visits.py"
# EKO-5-04 (the addendum's ADR-0003-C57): the owner's two decisions are changes of a visit too.
CHANGES = ("edit", "reschedule", "cancel", "decide_reschedule", "decide_cancel")


def scope_annotations(source: str) -> dict[str, str]:
    """Method name -> the annotation of its `scope` parameter, for the store's methods."""
    found: dict[str, str] = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef):
            for argument in node.args.args:
                if argument.arg == "scope" and argument.annotation is not None:
                    found[node.name] = ast.unparse(argument.annotation)
    return found


def change_scope_calls(source: str) -> set[str]:
    """Names of the ownership functions the service's change functions call."""
    called: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name.endswith(("_visit", "visit")):
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                    called.add(f"{node.name}:{call.func.id}")
    return called


def test_c44_every_change_of_a_visit_takes_the_own_records_scope() -> None:
    sources = app_sources()
    reached = {name for name in oc.owned_functions(sources) if name.startswith(VISITS)}
    assert {f"{VISITS}:{name}" for name in CHANGES} <= reached, reached
    annotations = scope_annotations((REPO_ROOT / VISITS).read_text(encoding="utf-8"))
    assert {name: annotations.get(name) for name in CHANGES} == dict.fromkeys(CHANGES, "OwnedBy")
    assert oc.unscoped_functions(sources) == []
    assert oc.scope_constructions(sources) == []


def test_c44_the_service_takes_the_change_scope_from_the_rep_requirement() -> None:
    called = change_scope_calls((REPO_ROOT / SERVICE).read_text(encoding="utf-8"))
    for name in (
        "edit_visit", "reschedule_visit", "cancel_visit", "decide_reschedule_visit",
        "decide_cancel_visit",
    ):  # fmt: skip
        assert f"{name}:visit_change_scope" in called, sorted(called)
        assert f"{name}:visibility_scope" not in called


def test_c44_contrast_a_change_taking_a_visibility_scope_is_found() -> None:
    planted = (
        "class VisitStore:\n"
        "    def cancel(self, scope: VisibilityScope, visit_id):\n"
        "        return None\n"
    )
    assert scope_annotations(planted) == {"cancel": "VisibilityScope"}
    service = (
        "def cancel_visit(store, caller):\n    return store.cancel(visibility_scope(caller))\n"
    )
    assert "cancel_visit:visibility_scope" in change_scope_calls(service)
