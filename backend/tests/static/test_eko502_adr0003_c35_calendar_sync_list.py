"""EKO-5-02, ADR-0003-C35 as restated by the EKO-5-02 ADR-0003 addendum draft (Q-A1 A, a declared
deviation), and ADR-0003-C55: a function under `backend/app/data/` that reads an owned table takes
a required scope or is on one of two closed lists held in the check; the calendar-sync list in the
check equals the list held here; a listed calendar-sync function that writes an owned row, names
an owned column outside its stated set, or is named by a module a request reaches fails; neither
the event record table nor the flag table is owned; the worker's job code builds no scope. Run on
the repository's sources and on planted fixtures, so each half can fail.
"""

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
