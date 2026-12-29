"""#392: the VIS-10 edit of an ended Awaiting-decision visit V racing an archive or a reassignment
of V's customer is judged on the customer as that operation commits it: 409 `restore it first`, 403
`not permitted`, V untouched. Neither operation selects V, as it has ended, so only the customer row
can serialise them. A later visit W of the same customer, held by the test, keeps the archive or the
reassignment in flight. Contrast, one element changed (the customer): the edit does not wait.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double; every value is synthetic.
"""

from collections.abc import Callable

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser
from tests.runtime.eko301.conftest import MANAGER, REP_A, REP_B
from tests.runtime.eko411.conftest import (
    HOLD_VISIT,
    archive_call,
    edit_call,
    interleaved,
    reassign_call,
)
from tests.runtime.eko502.conftest import Mirror, make_customer, plan
from tests.runtime.eko504.conftest import (
    NOT_PERMITTED,
    RESTORE_FIRST,
    after_the_end,
    answer,
    deleted_in_google,
    linked,
    visit_row,
)

pytestmark = pytest.mark.runtime

GRANT = "rt-392-411"
LATER = {"start": ("2026-12-03", "10:00"), "end": ("2026-12-03", "11:00")}
CHANGED = (("2026-12-02", "09:00"), ("2026-12-02", "10:30"))


@pytest.mark.parametrize(
    ("operation", "done", "refusal"),
    [
        (archive_call, 200, RESTORE_FIRST),
        (lambda manager, customer: reassign_call(manager, customer, REP_B), 204, NOT_PERMITTED),
    ],
    ids=["archive", "reassignment"],
)
def test_392_the_edit_waits_and_is_refused(
    mirror: Mirror,
    operation: Callable[[Browser, str], httpx.Response],
    done: int,
    refusal: tuple[int, dict[str, str]],
) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    customer_id = make_customer(rep)
    v, _ = deleted_in_google(mirror, rep, GRANT, customer_id)
    rep = after_the_end(mirror, REP_A, ["rep"])
    w = plan(rep, customer_id, **LATER)
    mirror.login(REP_B, ["rep"])
    manager = mirror.login(MANAGER, ["manager"])
    before = visit_row(mirror.pg, v)

    first, edited, waited = interleaved(
        mirror.pg,
        HOLD_VISIT,
        (w,),
        lambda: operation(manager, customer_id),
        lambda: edit_call(rep, v, *CHANGED),
    )

    assert first.status_code == done, first.text[:300]
    assert answer(edited) == refusal
    assert waited is True
    assert visit_row(mirror.pg, v) == before


def test_392_contrast_an_edit_on_another_customers_visit_does_not_wait(mirror: Mirror) -> None:
    rep = linked(mirror, REP_A, ["rep"], GRANT)
    archived_customer = make_customer(rep)
    v, _ = deleted_in_google(mirror, rep, GRANT, make_customer(rep))
    rep = after_the_end(mirror, REP_A, ["rep"])
    w = plan(rep, archived_customer, **LATER)
    manager = mirror.login(MANAGER, ["manager"])
    before = visit_row(mirror.pg, v)

    archived, edited, waited = interleaved(
        mirror.pg,
        HOLD_VISIT,
        (w,),
        lambda: archive_call(manager, archived_customer),
        lambda: edit_call(rep, v, *CHANGED),
    )

    assert archived.status_code == 200, archived.text[:300]
    assert edited.status_code == 200, edited.text[:300]
    assert waited is False
    assert visit_row(mirror.pg, v) != before
