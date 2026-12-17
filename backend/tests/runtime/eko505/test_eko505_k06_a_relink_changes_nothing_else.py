"""EKO-5-05 K-06 (VIS-8 "unlinking does not delete events"; ADR-0006 *Lost access*, *Ownership*,
C28; ADR-0005 *What may appear in logs*; the addendum draft, section 5): after an unlink and a
relink of the same account, every event of the earlier link is byte-equal but the one a replayed
job changed; a relink changes no customer, note or action row, no other owner's visit, link row,
job or due instant, and sends no request for another owner's calendar; another owner's held link
stays held; no log line of the comparison holds a customer value, an event identifier or a token.

Runtime, on real PostgreSQL 18, the OIDC stub and the Google test double with its account model;
every value is synthetic.
"""

import json
import logging
from typing import Any

import pytest

from tests.runtime.eko301.conftest import REP_A, REP_AND_MANAGER, REP_B
from tests.runtime.eko303.test_eko303_k06_no_nip_in_any_log import every_logger_at_debug
from tests.runtime.eko501.conftest import rows_of
from tests.runtime.eko502.conftest import (
    PHONE,
    Mirror,
    edit,
    event_id_of,
    make_customer,
    plan,
)
from tests.runtime.eko503.conftest import poll
from tests.runtime.eko505.conftest import (
    HELD,
    compare,
    first_link,
    link_answer,
    link_state,
    lose,
)
from tests.support import google_double as gd

pytestmark = pytest.mark.runtime

GRANT_A = "rt-eko505-k06-a"
AGAIN_A = "rt-eko505-k06-a-again"
GRANT_B = "rt-eko505-k06-b"
GRANT_C = "rt-eko505-k06-c"
GRANT_D = "rt-eko505-k06-d"
AGAIN_D = "rt-eko505-k06-d-again"
NAME_A = "Gospodarstwo Szóste 505"
# A fourth synthetic rep, whose link stays held through A's relink.
REP_D = "5a1e0301-0000-4000-8000-0000000000dd"


def event_text(mirror: Mirror, grant: str, event_id: str) -> str:
    stored = mirror.calendar.of(grant)[event_id]
    return json.dumps([stored.body, stored.etag, stored.updated.isoformat(), stored.status],
                      sort_keys=True)  # fmt: skip


def test_eko505_k06_unlink_then_relink_touches_no_event_but_by_replayed_jobs(
    mirror: Mirror,
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT_A)
    customer = make_customer(rep, NAME_A)
    visits = [
        plan(rep, customer, start=(day, "10:00"), end=(day, "11:00"))
        for day in ("2026-11-30", "2026-12-01", "2026-12-02")
    ]
    mirror.run()
    events = {v: event_id_of(mirror.pg, v) for v in visits}
    before = {v: event_text(mirror, GRANT_A, e) for v, e in events.items()}
    lose(mirror, rep, REP_A, "unlink")
    assert {v: event_text(mirror, GRANT_A, e) for v, e in events.items()} == before
    changed = visits[1]
    edit(rep, changed, start=("2026-12-01", "12:00"), end=("2026-12-01", "13:00"))
    mirror.calendar.forget()

    answer = link_answer(mirror, rep, AGAIN_A, GRANT_A)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)
    mirror.run()

    for visit_id, event_id in events.items():
        if visit_id == changed:
            continue
        assert event_text(mirror, AGAIN_A, event_id) == before[visit_id], visit_id
    # Contrast: the one replayed job patched its event, and only it.
    assert event_text(mirror, AGAIN_A, events[changed]) != before[changed]
    written = [r for r in mirror.calendar.writes()]
    assert [r.operation for r in written] == ["patch"]
    assert events[changed] in written[0].path


def others(mirror: Mirror) -> dict[str, list[str]]:
    """Every row the relink of A may not change: customers, contacts, notes, actions, other
    owners' visits, link rows and jobs."""
    found = {t: rows_of(mirror.pg, t) for t in ("customer", "customer_contact", "note", "action",
                                                "action_status_change")}  # fmt: skip
    found["visits of others"] = [
        str(r[0]) for r in mirror.pg.rows(
            "SELECT to_jsonb(v)::text FROM visit v WHERE owner_subject <> %s ORDER BY id",
            (REP_A,),
        )
    ]  # fmt: skip
    found["links of others"] = [
        str(r[0]) for r in mirror.pg.rows(
            "SELECT to_jsonb(l)::text FROM calendar_link l WHERE owner_subject <> %s ORDER BY id",
            (REP_A,),
        )
    ]  # fmt: skip
    found["jobs of others"] = [
        str(r[0]) for r in mirror.pg.rows(
            "SELECT to_jsonb(j)::text FROM background_job j WHERE record_id NOT IN "
            "(SELECT id FROM calendar_event WHERE owner_subject = %s UNION "
            "SELECT id FROM calendar_link WHERE owner_subject = %s) ORDER BY id",
            (REP_A, REP_A),
        )
    ]  # fmt: skip
    return found


def owner_with_event(mirror: Mirror, subject: str, grant: str, name: str) -> tuple[Any, str]:
    rep = mirror.login(subject, ["rep"])
    first_link(mirror, rep, grant)
    visit_id = plan(rep, make_customer(rep, name))
    mirror.run()
    return rep, visit_id


def test_eko505_k06_relink_changes_no_other_record_or_owner(mirror: Mirror) -> None:
    # B: a working link; C: access lost, with a suspended change; D: held, none found.
    owner_with_event(mirror, REP_B, GRANT_B, "Gospodarstwo B 505")
    rep_c, visit_c = owner_with_event(mirror, REP_AND_MANAGER, GRANT_C, "Gospodarstwo C 505")
    rep_d, _ = owner_with_event(mirror, REP_D, GRANT_D,
                                "Gospodarstwo D 505")  # fmt: skip
    rep_a, visit_a = owner_with_event(mirror, REP_A, GRANT_A, NAME_A)
    mirror.double.refresh_mode = gd.INVALID_GRANT
    mirror.clock.advance(minutes=2)
    poll(mirror)
    mirror.double.refresh_mode = gd.ACCEPT
    assert {link_state(mirror, s) for s in (REP_A, REP_B, REP_AND_MANAGER)} == {"access_lost"}
    edit(rep_c, visit_c, start=("2026-11-30", "12:00"), end=("2026-11-30", "13:00"))
    answer = link_answer(mirror, rep_d, AGAIN_D, AGAIN_D)
    assert (answer.status_code, answer.json()) == (200, HELD)
    answer = link_answer(mirror, mirror.login(REP_B, ["rep"]), GRANT_B + "-2", GRANT_B)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)
    assert link_state(mirror, REP_D) == "held_unused"
    assert link_state(mirror, REP_B) == "linked"
    edit(rep_a, visit_a, start=("2026-11-30", "14:00"), end=("2026-11-30", "15:00"))
    before = others(mirror)
    mirror.calendar.forget()
    mirror.double.forget()
    # QA (M-EKO-5-05-13): C's suspended job is due at its commit instant; on the same instant a
    # resume of every owner's jobs would leave its due instant unchanged and go unseen.
    mirror.clock.advance(seconds=30)

    answer = link_answer(mirror, rep_a, AGAIN_A, GRANT_A)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)

    assert link_state(mirror, REP_A) == "linked"
    assert others(mirror) == before
    assert {r.grant for r in mirror.calendar.all()} == {AGAIN_A}
    assert {r.form.get("refresh_token") for r in mirror.double.refreshes()} == {AGAIN_A}
    assert link_state(mirror, REP_D) == "held_unused"


def test_eko505_k06_no_customer_value_event_identifier_or_token_in_a_comparison_log(
    mirror: Mirror, caplog: pytest.LogCaptureFixture
) -> None:
    rep = mirror.login(REP_A, ["rep"])
    first_link(mirror, rep, GRANT_A)
    customer = make_customer(rep, NAME_A)
    listed = plan(rep, customer)
    missing = plan(rep, customer, start=("2026-12-01", "10:00"), end=("2026-12-01", "11:00"))
    mirror.run()
    lose(mirror, rep, REP_A, "refused-refresh")
    mirror.calendar.cancel(GRANT_A, event_id_of(mirror.pg, missing))
    identifiers = [event_id_of(mirror.pg, v) for v in (listed, missing)]
    every_logger_at_debug(caplog)
    caplog.clear()

    answer = link_answer(mirror, rep, AGAIN_A, GRANT_A)
    assert (answer.status_code, answer.json()) == (200, HELD)
    compare(mirror)

    formatter = logging.Formatter("%(name)s %(levelname)s %(message)s")
    own = [r for r in caplog.records if r.name.startswith("app.")]
    logged = "\n".join(formatter.format(r) + " " + repr(vars(r)) for r in own)
    for value in (NAME_A, PHONE, "ul. Polna 5", AGAIN_A, REP_A, *identifiers):
        assert value not in logged, value
    # Contrast: the capture is live and the comparison logged its outcome.
    assert any(r.name == "app.services.calendar_relink" for r in own), [r.name for r in own]
    assert link_state(mirror, REP_A) == "linked"
