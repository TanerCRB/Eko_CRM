"""EKO-4-05 K-02, QA (ADR-0002 *Now, today*, ADR-0002-C14): the reminders read's "today", the bind
value its due rule is judged against and the "today" each entry's Overdue is computed with, is
the clock's Europe/Warsaw day whatever the process zone, proven in a child process started with
each zone.

The runtime K-02 tests set the zone through `time.tzset`, which Windows lacks, so on a Windows
host whose own zone is Europe/Warsaw a reminders "today" read from the process zone
(`clock.now().astimezone().date()`) passes them. A zone given as `TZ` when a process starts takes
effect on Linux and Windows alike, written as a POSIX zone both read. The child calls the
reminders use case itself with a store double that records the "today" it is given, and prints
the local date of an instant as well, so a run in which the zone did not change is caught instead
of passing vacuously.
"""

import json
import os
import subprocess
import sys

import pytest

from tests.support.repo import REPO_ROOT

BACKEND = REPO_ROOT / "backend"
# POSIX zones (standard offset west of UTC, positive) that glibc and the Windows C runtime read.
ZONES = ["UTC0", "EST5EDT", "JST-9"]
CHILD = """
import json
import uuid
from datetime import UTC, date, datetime
from app.domain.actions import Action, ActionStatus
from app.domain.caller import Caller, Role
from app.services.actions import due_actions

DUES = [date(2026, 12, 31), date(2027, 1, 1), date(2026, 7, 14)]


class Clock:
    def __init__(self, at):
        self.at = at

    def now(self):
        return self.at


class Store:
    def __init__(self):
        self.today = None

    def find_due(self, scope, selection, today):
        self.today = today
        return [
            Action(
                uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), "qa-405", "qa-405", "Opis", due,
                ActionStatus.TO_DO, False, datetime(2026, 1, 1, tzinfo=UTC), None, None,
            )
            for due in DUES
        ]


caller = Caller("qa-405", None, frozenset({Role.REP}))
instants = [
    datetime(2026, 12, 31, 22, 59, 59, tzinfo=UTC),
    datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC),
    datetime(2026, 7, 14, 15, 30, 0, tzinfo=UTC),
]
today, overdue = [], []
for instant in instants:
    store = Store()
    shown = due_actions(store, caller, Clock(instant))
    today.append(store.today.isoformat())
    overdue.append([entry.overdue for entry in shown])
late = datetime(2026, 7, 14, 23, 30, tzinfo=UTC).timestamp()
print(json.dumps({  # leftovers-allow: the child process reports its result on stdout
    "today": today,
    "overdue": overdue,
    "local": datetime.fromtimestamp(late).date().isoformat(),
}))
"""
# Each instant's Warsaw day differs from its day in at least one of the zones: the first from
# Tokyo's, the second from UTC's and New York's, the third from Tokyo's.
TODAY = ["2026-12-31", "2027-01-01", "2026-07-14"]
# Overdue of actions due 2026-12-31, 2027-01-01 and 2026-07-14 on each of those days.
OVERDUE = [[False, False, True], [True, False, True], [False, False, False]]
# 23:30 UTC on 14 July is 14 July at UTC and in New York, 15 July in Tokyo.
LOCAL = {"UTC0": "2026-07-14", "EST5EDT": "2026-07-14", "JST-9": "2026-07-15"}


def child(zone: str) -> dict[str, object]:
    env = {**os.environ, "TZ": zone, "PYTHONPATH": str(BACKEND)}
    done = subprocess.run(
        [sys.executable, "-c", CHILD],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    found: dict[str, object] = json.loads(done.stdout)
    return found


@pytest.mark.parametrize("zone", ZONES)
def test_qa_k02_the_reminders_today_and_overdue_are_warsaw_ones_whatever_the_process_zone(
    zone: str,
) -> None:
    found = child(zone)
    assert found["local"] == LOCAL[zone], "the child's zone did not change: the run is vacuous"
    assert found["today"] == TODAY, zone
    assert found["overdue"] == OVERDUE, zone


def test_qa_k02_contrast_the_child_local_date_follows_its_zone() -> None:
    # The one element that changes between the children is the zone, and the local date moves.
    assert child("UTC0")["local"] != child("JST-9")["local"]
