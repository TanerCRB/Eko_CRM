"""EKO-5-02, ADR-0003-C35 as restated by the EKO-5-02 ADR-0003 addendum draft (Q-A1 A, a declared
deviation), and ADR-0003-C55: a function under `backend/app/data/` that reads an owned table takes
a required scope or is on one of two closed lists held in the check; the calendar-sync list in the
check equals the list held here; a listed calendar-sync function that writes an owned row, names
an owned column outside its stated set, or is named by a module a request reaches fails; neither
the event record table nor the flag table is owned; the worker's job code builds no scope. Run on
the repository's sources and on planted fixtures, so each half can fail.

ADR-0003-C35 as restated by EKO-5-03 (its addendum draft, section 9, Q-A7 A): the list holds three
more functions, a read by one owner's subject that names no customer column, and two writes by one
visit's identifier, each writing only the visit columns it names; any other listed function writing
an owned row still fails. EKO-4-11 adds `create_sent`, which judges one visit's customer before a
create is sent and is the only listed function that may name the customer's owner.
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
        # EKO-5-03 (Q-A7 A).
        "backend/app/data/calendar_events.py:read_owner_events",
        "backend/app/data/calendar_events.py:apply_provider_times",
        "backend/app/data/calendar_events.py:record_awaiting_decision",
        # EKO-4-11 (#393).
        "backend/app/data/calendar_events.py:create_sent",
        # EKO-5-06 (#380).
        "backend/app/data/calendar_events.py:move_marked_visits",
    }
)
WORKER_JOB_CODE = (
    "backend/app/services/calendar_sync.py",
    "backend/app/services/calendar_poll.py",
    # EKO-5-05: the relink comparison, which reaches the poll's listed functions.
    "backend/app/services/calendar_relink.py",
    "backend/app/worker.py",
)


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
THREE = frozenset(
    f"{LISTED}:{name}"
    for name in ("read_sync_visit", "end_stopped_jobs", "queue_unmirrored_visits")
)


def test_c35_d16_the_check_pins_exactly_the_eight_functions() -> None:
    assert oc.CALENDAR_SYNC_NAMES == {
        "read_sync_visit", "end_stopped_jobs", "queue_unmirrored_visits",
        "read_owner_events", "apply_provider_times", "record_awaiting_decision",
        "create_sent", "move_marked_visits",
    }  # fmt: skip
    assert {entry.partition(":")[2] for entry in oc.CALENDAR_SYNC_READS} == oc.CALENDAR_SYNC_NAMES
    assert oc.WHOLE_TABLE_READS == {
        "end_stopped_jobs", "queue_unmirrored_visits", "move_marked_visits",
    }  # fmt: skip


JUDGEMENT_OK = """
from app.data.models import CalendarEventRow, CustomerRow, VisitRow


def create_sent(self, record_id, visit_id, now) -> bool:
    allowed = connection.execute(
        select(CustomerRow.owner_subject == VisitRow.owner_subject)
        .join(VisitRow, VisitRow.customer_id == CustomerRow.id)
        .where(VisitRow.id == visit_id)
    ).scalar_one_or_none()
    connection.execute(update(CalendarEventRow).where(CalendarEventRow.id == record_id))
    return bool(allowed)
"""


def test_c35_eko411_the_create_judgement_is_by_one_visit_and_alone_names_the_customers_owner() -> (
    None
):
    judging = frozenset({f"{LISTED}:create_sent"})
    assert oc.calendar_sync_problems(one_listed(JUDGEMENT_OK), judging) == []

    every_visit = JUDGEMENT_OK.replace("        .where(VisitRow.id == visit_id)\n", "")
    assert oc.calendar_sync_problems(one_listed(every_visit), judging) == [
        f"{LISTED}:create_sent: reads without a by-one-visit filter"
    ]
    more = JUDGEMENT_OK.replace("select(CustomerRow.owner_subject", "select(CustomerRow.name")
    assert oc.calendar_sync_problems(one_listed(more), judging) == [
        f"{LISTED}:create_sent: names CustomerRow.name, outside the calendar-sync columns"
    ]
    other = READING_OK.replace("CustomerRow.name", "CustomerRow.owner_subject")
    assert oc.calendar_sync_problems(
        one_listed(other), frozenset({f"{LISTED}:read_sync_visit"})
    ) == [
        f"{LISTED}:read_sync_visit: names CustomerRow.owner_subject, outside the calendar-sync"
        " columns"
    ]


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
    assert any("not one of the eight functions" in problem for problem in found), found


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


# EKO-5-03 (Q-A7 A): the by-owner read and the two named writes. ------------------------------

OWNER_READ_OK = """
from app.data.models import VisitRow


def read_owner_events(self, owner_subject):
    return select(CalendarEventRow.id, VisitRow.starts_at, VisitRow.awaiting_decision).where(
        CalendarEventRow.owner_subject == owner_subject
    )
"""
# Each write's locked visit select holds the owner and transfer-mark condition of the amendment
# of 2026-12-14 (S-01): the owner column is named there, never written or returned.
WRITES_OK = """
from app.data.models import VisitRow


def apply_provider_times(self, visit_id, record_id, starts_at, ends_at):
    select(VisitRow.id).where(VisitRow.id == visit_id, VisitRow.cancelled.is_(False),
        VisitRow.owner_subject == select(CalendarEventRow.owner_subject).where(
            CalendarEventRow.id == record_id).scalar_subquery(),
        not_(exists().where(VisitCalendarTransferRow.visit_id == VisitRow.id)))
    connection.execute(
        update(VisitRow)
        .where(VisitRow.id == visit_id)
        .values(starts_at=starts_at, ends_at=ends_at, moved=or_(VisitRow.moved, True))
    )


def record_awaiting_decision(self, visit_id, record_id):
    select(VisitRow.id).where(VisitRow.id == visit_id, VisitRow.awaiting_decision.is_(False),
        VisitRow.owner_subject == select(CalendarEventRow.owner_subject).where(
            CalendarEventRow.id == record_id).scalar_subquery(),
        not_(exists().where(VisitCalendarTransferRow.visit_id == VisitRow.id)))
    connection.execute(
        update(VisitRow).where(VisitRow.id == visit_id).values(awaiting_decision=True)
    )
"""
EKO503 = frozenset(
    f"{LISTED}:{name}"
    for name in ("read_owner_events", "apply_provider_times", "record_awaiting_decision")
)


def test_c35_eko503_the_by_owner_read_and_the_named_writes_within_their_rules_pass() -> None:
    assert oc.calendar_sync_problems(one_listed(OWNER_READ_OK + WRITES_OK), EKO503) == []


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ("VisitRow.awaiting_decision).where(", "CustomerRow.name).where(",
         "names CustomerRow.name, outside the calendar-sync columns"),
        ("CalendarEventRow.owner_subject == owner_subject", "CalendarEventRow.state == 'x'",
         "reads without a by-owner filter"),
        ("def read_owner_events(self, owner_subject):",
         "def read_owner_events(self, scope: VisibilityScope, owner_subject):",
         "takes a visibility scope"),
    ],
    ids=["customer-column", "no-owner-filter", "takes-a-scope"],
)  # fmt: skip
def test_c35_eko503_contrast_a_by_owner_read_outside_its_rules_fails(
    old: str, new: str, expected: str
) -> None:
    source = OWNER_READ_OK.replace(old, new)
    assert source != OWNER_READ_OK
    found = oc.calendar_sync_problems(one_listed(source + WRITES_OK), EKO503)
    assert f"{LISTED}:read_owner_events: {expected}" in found, found


@pytest.mark.parametrize(
    "old, new, expected",
    [
        ("moved=or_(VisitRow.moved, True))", "moved=True, own_address=None)",
         "apply_provider_times: writes VisitRow.own_address, beyond its columns"),
        (".values(awaiting_decision=True)", ".values(awaiting_decision=True, cancelled=True)",
         "record_awaiting_decision: writes VisitRow.cancelled, beyond its columns"),
        ("update(VisitRow).where(VisitRow.id == visit_id).values(awaiting_decision=True)",
         "update(CustomerRow).where(VisitRow.id == visit_id).values(awaiting_decision=True)",
         "record_awaiting_decision: `update` writes the owned table CustomerRow"),
        ("update(VisitRow).where(VisitRow.id == visit_id).values(awaiting_decision=True)",
         "delete(VisitRow).where(VisitRow.id == visit_id)",
         "record_awaiting_decision: `delete` writes an owned table"),
        ("        .where(VisitRow.id == visit_id)\n", "",
         "apply_provider_times: reads without a by-one-visit filter"),
        (".values(awaiting_decision=True)", ".values(awaiting_decision=True, owner_subject='x')",
         "record_awaiting_decision: writes VisitRow.owner_subject, beyond its columns"),
        ("VisitRow.cancelled.is_(False),", "VisitRow.own_address.is_(None),",
         "apply_provider_times: names VisitRow.own_address, outside the calendar-sync columns"),
    ],
    ids=["edit-beyond-columns", "awaiting-beyond-columns", "another-table", "a-delete",
         "no-visit-filter", "owner-written", "condition-beyond-columns"],
)  # fmt: skip
def test_c35_eko503_contrast_a_named_write_beyond_its_columns_fails(
    old: str, new: str, expected: str
) -> None:
    source = WRITES_OK.replace(old, new)
    assert source != WRITES_OK
    if expected.endswith("by-one-visit filter"):
        source = source.replace("select(VisitRow.id).where(VisitRow.id == visit_id, ", "select(")
        # The owner condition compares the record's identifier with a parameter, itself a by-one
        # filter; without that parameter only the removed visit filter could have held it.
        source = source.replace("visit_id, record_id, starts_at", "visit_id, starts_at")
    found = oc.calendar_sync_problems(one_listed(OWNER_READ_OK + source), EKO503)
    assert f"{LISTED}:{expected}" in found, found


def test_c35_eko503_contrast_the_same_write_in_an_unnamed_listed_function_fails() -> None:
    source = WRITES_OK.replace("def record_awaiting_decision(", "def read_sync_visit(")
    entries = (EKO503 - {f"{LISTED}:record_awaiting_decision"}) | {f"{LISTED}:read_sync_visit"}
    found = oc.calendar_sync_problems(one_listed(OWNER_READ_OK + source), entries)
    assert f"{LISTED}:read_sync_visit: `update` writes an owned table" in found, found
