"""EKO-4-04, ADR-0003-C47 static half (the EKO-4-04 ADR-0003 addendum; ADR-0003-C35, C36): the
action table and its status-history table are owned tables of the C35 check, so every `data`
function reading or writing them takes a required, typed scope and no module outside
`backend/app/data/` names them; and the scopes the action operations use are built only in
`backend/app/domain/ownership.py`. No owned table name is added to the check's field-name
exemption. The behavioural halves are K-01 to K-04 under `tests/runtime/eko404/`.
"""

from tests.static.test_eko301_adr0003_c35_owned_tables_scoped import app_sources
from tests.support import ownership_checks as oc

ACTIONS = "backend/app/data/actions.py"


def test_c47_the_action_tables_and_models_are_owned() -> None:
    assert {"action", "action_status_change"} <= oc.OWNED_TABLES
    assert {"ActionRow", "ActionStatusChangeRow"} <= oc.OWNED_MODELS
    # Neither is exempted as a field name: their bare names count as references outside `data`.
    assert oc.FIELD_NAMED_TABLES == frozenset({"note"})


def test_c47_every_action_store_function_takes_a_required_scope() -> None:
    sources = app_sources()
    reached = {name for name in oc.owned_functions(sources) if name.startswith(ACTIONS)}
    expected = (
        "create",
        "find",
        "find_all",
        "find_for_note",
        "find_for_customer",
        "history",
        "change_status",
        "edit",
    )
    assert {f"{ACTIONS}:{name}" for name in expected} <= reached, reached
    assert oc.unscoped_functions(sources) == []
    assert oc.outside_references(sources) == []
    assert oc.scope_constructions(sources) == []


def test_c47_contrast_an_unscoped_action_read_or_an_outside_reference_is_found() -> None:
    planted = {
        "backend/app/data/planted.py": (
            "from app.data.models import ActionRow\n\n\n"
            "def every_action(connection):\n"
            "    return connection.execute(select(ActionRow))\n\n\n"
            "def every_change(connection):\n"
            '    return connection.execute(text("SELECT * FROM action_status_change"))\n'
        ),
        "backend/app/services/planted.py": (
            'QUERY = "SELECT id FROM action"\n'
            "from app.data.models import ActionStatusChangeRow\n"
            'TABLE = table("action_status_change")\n'
        ),
    }
    assert oc.unscoped_functions(planted) == [
        "backend/app/data/planted.py:every_action: no scope parameter",
        "backend/app/data/planted.py:every_change: no scope parameter",
    ]
    assert oc.outside_references(planted) == [
        "backend/app/services/planted.py:1",
        "backend/app/services/planted.py:2",
        "backend/app/services/planted.py:3",
    ]
