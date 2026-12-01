"""EKO-4-03, ADR-0003-C45 static half (the EKO-4-03 ADR-0003 addendum; ADR-0003-C35, C36): the
note table is an owned table of the C35 check, so every `data` function reading or writing it
takes a required, typed scope and no module outside `backend/app/data/` names it; and the scopes
the note operations use are built only in `backend/app/domain/ownership.py`. The behavioural
halves are K-01, K-02 and K-03 under `tests/runtime/eko403/`.

The bare word `note` is also the customer contact's field (CUS-1): a request field in the API
and domain modules and a contact column in `backend/app/data/customers.py`. So the bare name,
quoted or as an identifier, is not counted as a reference to the note table; the model name
`NoteRow` and every SQL form still are, and every other owned table's bare name still is.
"""

from tests.static.test_eko301_adr0003_c35_owned_tables_scoped import app_sources
from tests.support import ownership_checks as oc

NOTES = "backend/app/data/notes.py"


def test_c45_the_note_table_and_model_are_owned() -> None:
    assert "note" in oc.OWNED_TABLES
    assert "NoteRow" in oc.OWNED_MODELS


def test_c45_every_note_store_function_takes_a_required_scope() -> None:
    sources = app_sources()
    reached = {name for name in oc.owned_functions(sources) if name.startswith(NOTES)}
    # Non-vacuity: the note store's creates, lists and edit reach the table.
    expected = ("create_on_visit", "create_on_customer", "find_for_visit", "find_for_customer")
    assert {f"{NOTES}:{name}" for name in (*expected, "edit")} <= reached, reached
    assert oc.unscoped_functions(sources) == []
    assert oc.outside_references(sources) == []
    assert oc.scope_constructions(sources) == []


def test_c45_contrast_an_unscoped_note_read_or_an_outside_reference_is_found() -> None:
    planted = {
        "backend/app/data/planted.py": (
            "from app.data.models import NoteRow\n\n\n"
            "def every_note(connection):\n"
            "    return connection.execute(select(NoteRow))\n"
        ),
        "backend/app/services/planted.py": (
            'QUERY = "SELECT id FROM note"\n'
            "from app.data.models import NoteRow\n"
            'JOINED = "SELECT 1 FROM customer JOIN note ON true"\n'
            'VISIT = table("visit")\n'
        ),
    }
    assert oc.unscoped_functions(planted) == [
        "backend/app/data/planted.py:every_note: no scope parameter"
    ]
    assert oc.outside_references(planted) == [
        "backend/app/services/planted.py:1",
        "backend/app/services/planted.py:2",
        "backend/app/services/planted.py:3",
        "backend/app/services/planted.py:4",
    ]


def test_c45_edge_the_contact_note_field_name_alone_is_not_a_reference() -> None:
    planted = {
        "backend/app/api/planted.py": '@field_validator("value", "note")\n',
        "backend/app/domain/planted.py": "LIMITS = {'note': 500}\n",
    }
    assert oc.outside_references(planted) == []


def test_c45_edge_the_contact_note_column_in_data_is_not_a_note_table_reference() -> None:
    planted = {
        "backend/app/data/planted.py": (
            "def contact_row(contact):\n"
            '    return {"note": contact.note}\n\n\n'
            "def touch(connection):\n"
            '    connection.execute(text("UPDATE note SET text = 1"))\n'
        ),
    }
    assert oc.unscoped_functions(planted) == [
        "backend/app/data/planted.py:touch: no scope parameter"
    ]
