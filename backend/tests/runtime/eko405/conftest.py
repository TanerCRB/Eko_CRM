"""EKO-4-05 carriers: EKO-4-04's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name and never edited, and the call of the reminders read. Every value is synthetic
(ADR-0005).
"""

import unicodedata
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from tests.runtime.eko201.conftest import Browser, FakeClock
from tests.runtime.eko301.conftest import (
    ADMINISTRATOR,
    MANAGER,
    REP_A,
    REP_AND_MANAGER,
    REP_B,
    ROLE_LESS,
    Crm,
)
from tests.runtime.eko401.conftest import customer
from tests.runtime.eko403.conftest import set_display_name
from tests.runtime.eko404 import conftest as eko404
from tests.runtime.eko404.conftest import body, create, created_id, own_note, plant_action
from tests.support.frontend_contract import REMINDERS_KEYS

pg = eko404.pg
clean = eko404.clean
stub = eko404.stub
clock = eko404.clock
make_app = eko404.make_app
browser_for = eko404.browser_for
clean_customers = eko404.clean_customers
crm = eko404.crm

REMINDERS = "/api/reminders"
SORTED_REMINDERS_KEYS = sorted(REMINDERS_KEYS)


def reminders(browser: Browser, **params: Any) -> httpx.Response:
    return browser.send("GET", REMINDERS, params=params or None)


def answered(response: httpx.Response) -> tuple[int, list[dict[str, Any]]]:
    """The count and the entries of a successful reminders answer, which holds nothing else."""
    assert response.status_code == 200, response.text[:500]
    shown: dict[str, Any] = response.json()
    assert sorted(shown) == SORTED_REMINDERS_KEYS, shown.keys()
    count: int = shown["count"]
    entries: list[dict[str, Any]] = shown["items"]
    return count, entries


def due_ids(response: httpx.Response) -> list[str]:
    """The entries' identifiers in the answer's order; the count must equal their number."""
    count, entries = answered(response)
    assert count == len(entries), (count, len(entries))
    return [entry["id"] for entry in entries]


NOW = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
TODAY, PAST = "2026-12-01", "2026-11-30"
TOKEN = "k405"
TEXT_MARKER = f"Oddzwonić-{TOKEN}-zażółć <i>tajne</i>"
TEXT_MARKERS = tuple(sorted({unicodedata.normalize(form, TEXT_MARKER) for form in ("NFC", "NFD")}))
# Rep A's name is stored in NFD, the manager's in NFC, so an answer is checked for both forms.
NAMES = {
    REP_A: unicodedata.normalize("NFD", f"Źdźbło-{TOKEN}-Ąnna"),
    REP_B: f"Bożena-{TOKEN}-Bis",
    MANAGER: unicodedata.normalize("NFC", f"Marek-{TOKEN}-Żuraw"),
    REP_AND_MANAGER: f"Celina-{TOKEN}-Obie",
}
SUBJECTS = (REP_A, REP_B, MANAGER, REP_AND_MANAGER)
NOT_PERMITTED = (403, {"detail": "not permitted"})
NOT_AUTHENTICATED = (401, {"detail": "not authenticated"})


def name_forms(subject: str) -> tuple[str, ...]:
    return tuple(sorted({unicodedata.normalize(f, NAMES[subject]) for f in ("NFC", "NFD")}))


class World:
    """K-03's fixture, every action due: rep A's customer with A1 (A's own, due today) and M1
    (created by the `manager`-only caller from its own note there, so owner A, author M); rep B's
    customer with B1 (B's own) and C2 (created there by the `rep`+`manager` caller, so owner B,
    author C); that caller's own customer with C1; and P, planted with owner and author A on B's
    customer. Every session is made before anything is measured."""

    def __init__(self, crm: Crm) -> None:
        self.crm = crm
        self.clock = FakeClock(NOW)
        crm.app.state.clock = self.clock
        self.rep_a: Browser = crm.login(REP_A, ["rep"])
        self.rep_b = crm.login(REP_B, ["rep"])
        self.manager = crm.login(MANAGER, ["manager"])
        self.both = crm.login(REP_AND_MANAGER, ["rep", "manager"])
        self.admin = crm.login(ADMINISTRATOR, ["administrator"])
        self.role_less = crm.login(ROLE_LESS, [])
        self.anonymous = crm.open_browser(crm.app)
        for subject, name in NAMES.items():
            set_display_name(crm.pg, subject, name)
        self.customer_a = customer(self.rep_a, "Gospodarstwo K03 405 A")
        self.note_a = own_note(self.rep_a, self.customer_a)
        self.a1 = created_id(create(self.rep_a, body(self.note_a, TEXT_MARKER, due_date=TODAY)))
        self.manager_note = own_note(self.manager, self.customer_a, "Notatka kierownika 405")
        self.m1 = created_id(
            create(self.manager, body(self.manager_note, "Od kierownika", due_date=PAST))
        )
        self.customer_b = customer(self.rep_b, "Gospodarstwo K03 405 B")
        self.note_b = own_note(self.rep_b, self.customer_b)
        self.b1 = created_id(create(self.rep_b, body(self.note_b, "Własna B", due_date=PAST)))
        self.customer_c = customer(self.both, "Gospodarstwo K03 405 C")
        self.note_c = own_note(self.both, self.customer_c)
        self.c1 = created_id(create(self.both, body(self.note_c, "Własna C", due_date=PAST)))
        self.note_cb = own_note(self.both, self.customer_b, "Notatka obu u B")
        self.c2 = created_id(create(self.both, body(self.note_cb, "Od C dla B", due_date=PAST)))
        self.planted = plant_action(
            crm.pg, self.note_b, REP_A, REP_A, due_date=PAST, description="Posadzona 405"
        )

    @property
    def callers(self) -> dict[str, Browser]:
        """The callers that get an answer."""
        return {
            "rep_a": self.rep_a,
            "rep_b": self.rep_b,
            "manager": self.manager,
            "both": self.both,
        }

    @property
    def expected(self) -> dict[str, set[str]]:
        return {
            "rep_a": {self.a1, self.m1},
            "rep_b": {self.b1, self.c2},
            "manager": {self.m1},
            "both": {self.c1, self.c2},
        }

    @property
    def refused(self) -> dict[str, tuple[Browser, tuple[int, dict[str, str]]]]:
        return {
            "administrator-only": (self.admin, NOT_PERMITTED),
            "role-less": (self.role_less, NOT_PERMITTED),
            "no-session": (self.anonymous, NOT_AUTHENTICATED),
        }


@pytest.fixture
def world(crm: Crm) -> World:
    return World(crm)
