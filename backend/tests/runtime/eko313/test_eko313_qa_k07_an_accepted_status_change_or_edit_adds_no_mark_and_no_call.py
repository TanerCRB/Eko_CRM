"""EKO-3-13 K-07, QA (ADR-0003-C54: "no status change or edit adds a transfer mark or opens an
outbound connection"): the K-01..K-03 race tests check the recorder and the transfer storage only
where the write is refused, so a mark or a call made by an accepted status change or edit was seen
by no test (QA, mutations M-EKO-3-13-08a and -08b survived; -08a and -08b as first run). Here rep
A's accepted reopen, start and edit of actions on its customer X, with no reassignment in flight,
open no outbound connection and leave the transfer storage empty. The contrast, one element changed:
a reassignment of X then queues exactly one create, for X's moved future visit (EKO-5-06), so the
observation is not blind. Runtime, on real PostgreSQL and the OIDC stub; every value is synthetic.
"""

import pytest

from tests.runtime.eko301.conftest import REP_B
from tests.runtime.eko307.conftest import NOW, marks, moved, queued, reassign
from tests.runtime.eko313.conftest import EDIT, Scene
from tests.runtime.eko401.test_eko401_k07_writes_only_the_visit_no_call_no_value_in_logs import (
    Outbound,
)
from tests.runtime.eko404.conftest import IN_PROGRESS, TO_DO, change, edit, ok

pytestmark = pytest.mark.runtime


def test_qa_k07_accepted_status_changes_and_edits_add_no_mark_and_open_no_connection(
    outbound: Outbound, scene: Scene
) -> None:
    assert outbound.addresses, "the recorder saw no login connection: it would see nothing"
    outbound.addresses.clear()
    assert marks(scene.pg) == queued(scene.pg) == {}
    assert ok(change(scene.rep_a, scene.d, TO_DO))["status"] == TO_DO
    assert ok(change(scene.rep_a, scene.o, IN_PROGRESS))["status"] == IN_PROGRESS
    assert ok(edit(scene.rep_a, scene.e, EDIT))["description"] == EDIT["description"]
    assert outbound.addresses == []
    assert marks(scene.pg) == queued(scene.pg) == {}

    moved(reassign(scene.manager, [scene.x], REP_B))
    assert marks(scene.pg) == {}
    assert queued(scene.pg) == {scene.fx: (REP_B, NOW)}
    assert outbound.addresses == []
