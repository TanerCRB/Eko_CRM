"""EKO-4-04 K-05, QA (ADR-0002 *Now, today*, ADR-0002-C14): the backend's Warsaw "today" and
Overdue do not depend on the process zone, proven in a child process started with each zone.

The developer's zone parameters change the zone only through `time.tzset`, which Windows lacks, so
on a Windows host whose zone is Europe/Warsaw they leave a "today" read from the local zone
(`datetime.fromtimestamp(...)`, which the ADR-0002-C13 source check does not list) undetected. A
process zone given as `TZ` when a process starts takes effect on Linux and Windows alike, written
as a POSIX zone both read. The child also prints the local date of the same instant, so a run in
which the zone did not change is caught instead of passing vacuously.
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
from datetime import UTC, date, datetime
from app.domain import warsaw
from app.domain.actions import ActionStatus, is_overdue
instants = [
    datetime(2026, 12, 31, 22, 59, 59, tzinfo=UTC),
    datetime(2026, 12, 31, 23, 0, 0, tzinfo=UTC),
    datetime(2026, 7, 14, 21, 59, 59, tzinfo=UTC),
    datetime(2026, 7, 14, 22, 0, 0, tzinfo=UTC),
    datetime(2026, 7, 14, 14, 30, 0, tzinfo=UTC),
]
dues = [date(2026, 12, 31)] * 2 + [date(2026, 7, 14)] * 2 + [date(2026, 7, 13)]
late = datetime(2026, 7, 14, 23, 30, tzinfo=UTC).timestamp()
print(json.dumps({  # leftovers-allow: the child process reports its result on stdout
    "today": [warsaw.today_of(i).isoformat() for i in instants],
    "overdue": [
        is_overdue(d, ActionStatus.TO_DO, warsaw.today_of(i)) for i, d in zip(instants, dues)
    ],
    "local": datetime.fromtimestamp(late).date().isoformat(),
}))
"""
TODAY = ["2026-12-31", "2027-01-01", "2026-07-14", "2026-07-15", "2026-07-14"]
OVERDUE = [False, True, False, True, True]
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
def test_qa_k05_today_and_overdue_are_the_warsaw_ones_whatever_the_process_zone(zone: str) -> None:
    found = child(zone)
    assert found["local"] == LOCAL[zone], "the child's zone did not change: the run is vacuous"
    assert found["today"] == TODAY, zone
    assert found["overdue"] == OVERDUE, zone


def test_qa_k05_contrast_the_child_local_date_follows_its_zone() -> None:
    # The one element that changes between the children is the zone, and the local date moves.
    assert child("UTC0")["local"] != child("JST-9")["local"]
