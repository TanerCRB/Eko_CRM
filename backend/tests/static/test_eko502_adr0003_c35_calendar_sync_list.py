"""EKO-5-02, ADR-0003-C35 as restated by the EKO-5-02 ADR-0003 addendum draft (Q-A1 A, a declared
deviation), and ADR-0003-C55: a function under `backend/app/data/` that reads an owned table takes
a required scope or is on one of two closed lists held in the check; the calendar-sync list in the
check equals the list held here; a listed calendar-sync function that writes an owned row, names
an owned column outside its stated set, or is named by a module a request reaches fails; neither
the event record table nor the flag table is owned; the worker's job code builds no scope. Run on
the repository's sources and on planted fixtures, so each half can fail.
"""

import pytest

from tests.static.test_eko301_adr0003_c35_owned_tables_scoped import app_sources
from tests.support import ownership_checks as oc

# Adding an entry is a gate-1 decision of the task that adds it (the EKO-5-02 addendum draft,
# section 1).
CALENDAR_SYNC_READS = frozenset(
    {
        "backend/app/data/calendar_events.py:read_sync_visit",
        "backend/app/data/calendar_events.py:end_stopped_jobs",
        "backend/app/data/calendar_events.py:queue_unmirrored_visits",
    }
)
WORKER_JOB_CODE = ("backend/app/services/calendar_sync.py", "backend/app/worker.py")


def test_c35_the_calendar_sync_list_in_the_check_is_the_list_held_here() -> None:
    assert oc.CALENDAR_SYNC_READS == CALENDAR_SYNC_READS


def test_c35_each_listed_function_exists_and_reaches_an_owned_table() -> None:
    owned = oc.owned_functions(app_sources())
    assert sorted(CALENDAR_SYNC_READS - set(owned)) == []


def test_c35_the_repository_passes_the_calendar_sync_check() -> None:
    sources = app_sources()
    assert oc.unscoped_functions(sources) == []
    assert oc.calendar_sync_problems(sources) == []


def test_c35_contrast_without_the_list_the_listed_functions_are_unscoped() -> None:
    found = oc.unscoped_functions(app_sources(), calendar_sync_reads=frozenset())
    assert sorted(found) == sorted(f"{entry}: no scope parameter" for entry in CALENDAR_SYNC_READS)


LISTED = "backend/app/data/calendar_events.py"
READING_OK = """
from app.data.models import CustomerRow, VisitRow


def read_sync_visit(engine, record_id):
    return select(VisitRow.owner_subject, CustomerRow.name).where(VisitRow.id == record_id)
"""
PLANTED = {
    "writes-an-owned-row": """
from app.data.models import VisitRow


def read_sync_visit(engine, record_id):
    connection.execute(update(VisitRow).values(moved=True))
""",
    "raw-sql-write": """
def read_sync_visit(engine, record_id):
    connection.execute(text("UPDATE visit SET moved = true"))
""",
    "names-the-nip": """
from app.data.models import CustomerRow


def read_sync_visit(engine, record_id):
    return select(CustomerRow.name, CustomerRow.nip)
""",
    "names-a-contact-note-through-a-module-tuple": """
from app.data.models import CustomerContactRow

COLUMNS = (CustomerContactRow.value, CustomerContactRow.note)


def read_sync_visit(engine, record_id):
    return select(*COLUMNS)
""",
    "names-the-nip-through-an-alias": """
from app.data.models import CustomerRow

_Customer = aliased(CustomerRow)


def read_sync_visit(engine, record_id):
    return select(_Customer.name, _Customer.nip)
""",
    "names-the-voivodeship": """
from app.data.models import CustomerRow


def read_sync_visit(engine, record_id):
    return select(CustomerRow.voivodeship)
""",
    "takes-a-scope": """
from app.data.models import VisitRow


def read_sync_visit(engine, scope: VisibilityScope, record_id):
    return select(VisitRow.owner_subject)
""",
}


def one_listed(source: str) -> dict[str, str]:
    return {LISTED: source}


def test_c35_contrast_a_reading_function_within_its_columns_passes() -> None:
    entry = frozenset({f"{LISTED}:read_sync_visit"})
    assert oc.calendar_sync_problems(one_listed(READING_OK), entry) == []


def test_c35_contrast_each_planted_calendar_sync_violation_fails() -> None:
    entry = frozenset({f"{LISTED}:read_sync_visit"})
    for case, source in PLANTED.items():
        assert oc.calendar_sync_problems(one_listed(source), entry) != [], case


def test_c35_contrast_a_module_a_request_reaches_naming_a_listed_function_fails() -> None:
    entry = frozenset({f"{LISTED}:read_sync_visit"})
    files = {
        LISTED: READING_OK,
        "backend/app/services/visits.py": (
            "from app.data.calendar_events import read_sync_visit\nX = read_sync_visit\n"
        ),
        "backend/app/api/visits.py": "from app.services import visits\n",
    }
    found = oc.calendar_sync_problems(files, entry)
    assert found == ["backend/app/services/visits.py: a module a request reaches names "
                     "read_sync_visit"]  # fmt: skip
    files["backend/app/api/visits.py"] = "X = 1\n"
    assert oc.calendar_sync_problems(files, entry) == []


def test_c55_the_event_record_and_flag_tables_are_not_owned() -> None:
    from app.data.models import CalendarEventRow, VisitCalendarSyncRow

    for model in (CalendarEventRow, VisitCalendarSyncRow):
        assert model.__name__ not in oc.OWNED_MODELS
        assert model.__tablename__ not in oc.OWNED_TABLES


def test_c55_the_worker_job_code_builds_no_scope() -> None:
    sources = app_sources()
    for path in WORKER_JOB_CODE:
        assert path in sources, path
    found = oc.scope_constructions({p: sources[p] for p in WORKER_JOB_CODE})
    assert found == []
    planted = {WORKER_JOB_CODE[0]: "from app.domain.ownership import OwnedBy\nS = OwnedBy('x')\n"}
    assert oc.scope_constructions(planted) != []


# D-16 on #329 (additive): exactly three functions; only the two worker sweeps read without a
# by-one-visit filter, and they return a count or identifiers. ---------------------------------

SWEEPS_OK = """
from app.data.models import VisitRow


def read_sync_visit(self, record_id):
    return select(VisitRow.owner_subject).where(VisitRow.id == record_id)


def end_stopped_jobs(self) -> int:
    ended = connection.execute(select(VisitRow.id)).scalars().all()
    return len(ended)


def queue_unmirrored_visits(self, now) -> list[uuid.UUID]:
    return list(connection.execute(select(VisitRow.id)).scalars().all())
"""
THREE = frozenset(f"{LISTED}:{name}" for name in oc.CALENDAR_SYNC_NAMES)


def test_c35_d16_the_check_pins_exactly_the_three_functions() -> None:
    assert oc.CALENDAR_SYNC_NAMES == {
        "read_sync_visit", "end_stopped_jobs", "queue_unmirrored_visits",
    }  # fmt: skip
    assert {entry.partition(":")[2] for entry in oc.CALENDAR_SYNC_READS} == oc.CALENDAR_SYNC_NAMES
    assert oc.WHOLE_TABLE_READS == {"end_stopped_jobs", "queue_unmirrored_visits"}


def test_c35_d16_contrast_the_three_within_their_rules_pass() -> None:
    assert oc.calendar_sync_problems(one_listed(SWEEPS_OK), THREE) == []


def test_c35_d16_contrast_a_planted_third_whole_table_function_fails() -> None:
    source = (
        SWEEPS_OK
        + """

def sweep_every_visit(self) -> int:
    return len(connection.execute(select(VisitRow.id)).scalars().all())
"""
    )
    found = oc.calendar_sync_problems(one_listed(source), THREE | {f"{LISTED}:sweep_every_visit"})
    assert f"{LISTED}:sweep_every_visit: reads without a by-one-visit filter" in found
    assert any("not one of the three functions" in problem for problem in found), found


@pytest.mark.parametrize(
    "returned",
    [
        "-> dict[str, Any]:\n    return dict(connection.execute(select(VisitRow.id)).one()"
        "._mapping)",
        "-> Row[Any]:\n    return connection.execute(select(VisitRow.id)).first()",
        "-> int:\n    return connection.execute(select(VisitRow.id)).one()",
        "-> list[Any]:\n    return connection.execute(select(VisitRow.id)).mappings().all()",
    ],
    ids=["mapping", "row-annotated", "row-under-int", "mappings"],
)
def test_c35_d16_contrast_a_sweep_returning_a_row_or_a_mapping_fails(returned: str) -> None:
    source = SWEEPS_OK.replace(
        "def end_stopped_jobs(self) -> int:\n"
        "    ended = connection.execute(select(VisitRow.id)).scalars().all()\n"
        "    return len(ended)",
        "def end_stopped_jobs(self) " + returned,
    )
    assert source != SWEEPS_OK
    found = oc.calendar_sync_problems(one_listed(source), THREE)
    assert any(problem.startswith(f"{LISTED}:end_stopped_jobs: ") for problem in found), found


def test_c35_d16_contrast_read_sync_visit_without_its_id_filter_fails() -> None:
    source = SWEEPS_OK.replace(".where(VisitRow.id == record_id)", "")
    assert source != SWEEPS_OK
    found = oc.calendar_sync_problems(one_listed(source), THREE)
    assert found == [f"{LISTED}:read_sync_visit: reads without a by-one-visit filter"]
