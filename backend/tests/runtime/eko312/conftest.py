"""EKO-3-12 carriers: EKO-3-05's (the shipped `create_app()` on real PostgreSQL 18, the local OIDC
stub, a real session per synthetic staff member, the application's clock the test's), bound here
by name, and what the engine-record criteria share: a capture of every logger at DEBUG or below,
the text a log record carries (its message, its arguments and every attribute), the scenarios of
K-01 and K-02, and the switch that builds the same application with only the protection off.

The protection's contrast replaces `app.data.database.hide_result_rows` with a function that
leaves the engine as SQLAlchemy built it; nothing else of the application changes. Every value is
synthetic (ADR-0005); the NIP is built at run time (EKO-3-02 G-7 A).
"""

import logging
import threading
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import Engine, text

from app.core.settings import Settings, load_settings
from app.data import database as database_module
from app.data.database import Database
from tests.runtime.eko201.conftest import AppFactory, Browser, FakeClock
from tests.runtime.eko301.conftest import CUSTOMERS, REP_A, REP_B, Crm, customer_url
from tests.runtime.eko305 import conftest as eko305
from tests.support import oidc_stub
from tests.support.eko302_nip import valid_nip
from tests.support.pg_instance import Postgres

pg = eko305.pg
clean = eko305.clean
stub = eko305.stub
clock = eko305.clock
make_app = eko305.make_app
browser_for = eko305.browser_for
clean_customers = eko305.clean_customers
crm = eko305.crm

ENGINE_LOGGER = "sqlalchemy.engine"
ROW_MESSAGE = "Row %r"
HIDDEN_PARAMETERS = "[SQL parameters hidden due to hide_parameters=True]"
REPS = "/api/reps"
VISITS = "/api/visits"
MANAGER_312 = "5a1e0312-0000-4000-8000-0000000000b1"
REP_312 = "5a1e0312-0000-4000-8000-0000000000a1"

# K-01's marker values. Name and town are sent in NFD and stored in NFC; the street holds a quote
# and a backslash; the long note is past SQLAlchemy's 300-character display cut, marker first.
MIN_NAME = "Łucja Ślęzak Znacznik-Min"
FULL_NAME = "Józef Gęślarz Znacznik-Pełny"
ONE_NAME = "Bożena Źdźbło Znacznik-Jedyny"
FULL_TOWN = "Źródła Znacznikowe"
STREET = "ul. O'Brien\\Znacznik 312"
PHONE_TYPED = "(601) 312 601"
PHONE_STORED = "+48601312601"
EMAIL = "znacznik312@farm.example.invalid"
EMAIL_NOTE = "Uwaga Znacznik kontaktu"
LONG_NOTE = "NotatkaZnacznikDluga" + "x" * 430
POSTAL = "45-312"
VOIVODESHIP = "opolskie"
COUNTY = "nyski"
TAX_ID = valid_nip(312_001)

# K-02's markers: a staff display name, a visit's own address, the ad-hoc table's value.
STAFF_NAME = "Bogusława Znacznikowa-Personel"
OWN_ADDRESS = "Pole Znacznikowe 312, za stodołą"
ADHOC_VALUE = "Wartość-Znacznik-Ad-Hoc-312"


def forms(*values: str) -> tuple[str, ...]:
    """Each value as stored and as sent (NFC and NFD), and as a record's `repr` shows it."""
    found: list[str] = []
    for value in values:
        for form in (
            value,
            unicodedata.normalize("NFC", value),
            unicodedata.normalize("NFD", value),
        ):
            found.extend((form, repr(form), repr(form)[1:-1]))
    return tuple(dict.fromkeys(found))


def bytes_forms(value: bytes) -> tuple[str, ...]:
    """A stored bytes value as a record's `repr` shows it: its first escaped characters, which
    survive the library's display cut, and its hexadecimal form."""
    shown = repr(value)[2:-1]
    return (shown[:48], value.hex()[:48])


CUSTOMER_MARKERS = forms(
    MIN_NAME,
    FULL_NAME,
    ONE_NAME,
    FULL_TOWN,
    STREET,
    PHONE_TYPED,
    PHONE_STORED,
    PHONE_STORED.removeprefix("+48"),
    EMAIL,
    EMAIL_NOTE,
    LONG_NOTE[:40],
    TAX_ID,
)


# Capture ----------------------------------------------------------------------------------------


def present_loggers() -> list[logging.Logger]:
    held = logging.root.manager.loggerDict.values()
    return [logging.root, *(logger for logger in held if isinstance(logger, logging.Logger))]


def capture_every_logger(caplog: pytest.LogCaptureFixture, level: int = logging.DEBUG) -> None:
    """The root and every logger present at `level` (DEBUG or below), `sqlalchemy.engine` and its
    children included; a logger created later inherits it from its parent."""
    caplog.set_level(level)
    for name, held in list(logging.root.manager.loggerDict.items()):
        if isinstance(held, logging.Logger):
            caplog.set_level(level, logger=name)
    caplog.clear()


def assert_every_logger_at_debug() -> None:
    assert logging.root.manager.disable == logging.NOTSET, "logging.disable() is in force"
    loggers = present_loggers()
    assert any(logger.name.startswith(f"{ENGINE_LOGGER}.") for logger in loggers)
    for logger in loggers:
        assert logger.getEffectiveLevel() <= logging.DEBUG, logger.name
        assert not logger.disabled, logger.name


def capture_at(caplog: pytest.LogCaptureFixture, level: int, engine_level: int) -> None:
    capture_every_logger(caplog, level)
    for name in [ENGINE_LOGGER, *logging.root.manager.loggerDict]:
        if name == ENGINE_LOGGER or name.startswith(f"{ENGINE_LOGGER}."):
            caplog.set_level(engine_level, logger=name)
    # `set_level` also sets the capture's handler; it stays at `level` for every other logger.
    caplog.handler.setLevel(level)


def _parts(value: object) -> list[str]:
    """`repr` and `str` of a value, and of every attribute it holds in a slot or its dict."""
    found = [repr(value), str(value)]
    names = [name for cls in type(value).__mro__ for name in getattr(cls, "__slots__", ())]
    names.extend(getattr(value, "__dict__", {}))
    for name in names:
        held = getattr(value, name, None)
        if held is not None:
            found.append(repr(held))
            if hasattr(held, "_mapping") or isinstance(held, tuple):
                found.extend(repr(item) for item in tuple(held))
    return found


def record_text(record: logging.LogRecord) -> str:
    """Everything a record carries: its message, its arguments and `vars(record)`."""
    parts = [str(record.msg), repr(record.args), repr(vars(record))]
    try:
        parts.append(record.getMessage())
    except (TypeError, ValueError, KeyError):
        pass
    args = record.args
    values = args.values() if isinstance(args, dict) else (args or ())
    for value in values:
        parts.extend(_parts(value))
    return "\n".join(parts)


def leaks(records: list[logging.LogRecord], markers: tuple[str, ...]) -> list[tuple[str, str]]:
    """(logger, marker) for each marker found in a record."""
    found = set()
    for record in records:
        carried = record_text(record)
        for marker in markers:
            if marker and marker in carried:
                found.add((record.name, marker))
    return sorted(found)


def engine_records(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    return [r for r in records if r.name == ENGINE_LOGGER or r.name.startswith(f"{ENGINE_LOGGER}.")]


def row_records(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    return [r for r in engine_records(records) if r.msg == ROW_MESSAGE]


def row_leaks(records: list[logging.LogRecord], markers: tuple[str, ...]) -> list[tuple[str, str]]:
    return leaks(row_records(records), markers)


# The protection's switch ------------------------------------------------------------------------


def _as_built(engine: Engine) -> None:
    """The contrast: the engine stays as SQLAlchemy built it."""


@pytest.fixture
def protection_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(database_module, "hide_result_rows", _as_built)


@pytest.fixture
def clean_copies(pg: Postgres) -> None:
    with pg.connect() as connection:
        connection.execute("TRUNCATE staff_display_name")


@pytest.fixture
def unprotected_crm(
    protection_off: None,
    make_app: AppFactory,
    browser_for: Callable[[FastAPI], Browser],
    stub: oidc_stub.Stub,
    pg: Postgres,
    clock: FakeClock,
    clean_customers: None,
) -> Crm:
    """The same application as `crm`, built with only the protection off."""
    app = make_app()
    app.state.clock = clock
    return Crm(app, pg, stub, browser_for)


# Steps ------------------------------------------------------------------------------------------


@dataclass
class Step:
    name: str
    response: Any
    records: list[logging.LogRecord]


@dataclass
class Run:
    steps: dict[str, Step] = field(default_factory=dict)

    @property
    def records(self) -> list[logging.LogRecord]:
        return [record for step in self.steps.values() for record in step.records]


class Recorder:
    """Runs named steps under the capture and keeps each step's own records."""

    def __init__(self, caplog: pytest.LogCaptureFixture) -> None:
        self.caplog = caplog
        self.run = Run()

    def step(self, name: str, call: Callable[[], Any]) -> Any:
        start = len(self.caplog.records)
        response = call()
        self.run.steps[name] = Step(name, response, list(self.caplog.records[start:]))
        return response


def ok(response: httpx.Response, status: int = 200) -> httpx.Response:
    assert response.status_code == status, response.text[:300]
    return response


# K-01: a rep's customer create, edit, read and list ----------------------------------------------


def full_body(name: str = FULL_NAME, tax_id: str = TAX_ID) -> dict[str, Any]:
    return {
        "name": unicodedata.normalize("NFD", name),
        "country": "PL",
        "street": STREET,
        "postal_code": POSTAL,
        "town": unicodedata.normalize("NFD", FULL_TOWN),
        "voivodeship": VOIVODESHIP,
        "county": COUNTY,
        "tax_id": tax_id,
        "contacts": [
            {"kind": "phone", "value": PHONE_TYPED, "note": LONG_NOTE, "primary": True},
            {"kind": "email", "value": EMAIL, "note": EMAIL_NOTE, "primary": False},
        ],
    }


def plant_low_customers(pg: Postgres, owner: str) -> None:
    """Two customers whose identifiers sort before any the application issues, so a customer the
    rep creates is the last row of the rep's list page."""
    for index in (1, 2):
        pg.rows(
            "INSERT INTO customer (id, name, country, owner_subject) "
            "VALUES (%s, %s, 'PL', %s) RETURNING id",
            (f"00000000-0000-4000-8000-00000000000{index}", f"Gospodarstwo {index}", owner),
        )


CUSTOMER_ROW_STEPS = ("edit", "read", "read-minimal", "list-one", "list-many", "archive",
                      "read-archived")  # fmt: skip


def customer_reads(
    crm: Crm,
    caplog: pytest.LogCaptureFixture,
    level: int = logging.DEBUG,
    engine_level: int | None = None,
) -> Run:
    """K-01's scenario: every logger at `level` while a rep creates, edits, reads, lists and
    archives customers through the API; each step's records kept apart. `engine_level` sets
    `sqlalchemy.engine` and its children apart (K-03's contrast)."""
    rep_a = crm.login(REP_A, ["rep"])
    rep_b = crm.login(REP_B, ["rep"])
    plant_low_customers(crm.pg, REP_A)
    capture_at(caplog, level, level if engine_level is None else engine_level)
    if engine_level is None:
        assert_every_logger_at_debug()
    record = Recorder(caplog)
    minimal = record.step(
        "create-minimal",
        lambda: ok(
            rep_a.send("POST", CUSTOMERS, json={"name": unicodedata.normalize("NFD", MIN_NAME)}),
            201,
        ),
    ).json()["id"]
    full = record.step(
        "create-full", lambda: ok(rep_a.send("POST", CUSTOMERS, json=full_body()), 201)
    ).json()["id"]
    record.step("edit", lambda: ok(rep_a.send("PUT", customer_url(full), json=full_body())))
    record.step("read", lambda: ok(rep_a.send("GET", customer_url(full))))
    record.step("read-minimal", lambda: ok(rep_a.send("GET", customer_url(minimal))))
    record.step(
        "create-one",
        lambda: ok(
            rep_b.send("POST", CUSTOMERS, json={"name": unicodedata.normalize("NFD", ONE_NAME)}),
            201,
        ),
    )
    record.step("list-one", lambda: ok(rep_b.send("GET", CUSTOMERS)))
    record.step("list-many", lambda: ok(rep_a.send("GET", CUSTOMERS)))
    record.step("archive", lambda: ok(rep_a.send("POST", f"{customer_url(full)}/archive")))
    record.step("read-archived", lambda: ok(rep_a.send("GET", customer_url(full))))
    if engine_level is None:
        assert_every_logger_at_debug()
    return record.run


def assert_rows_were_read(run: Run) -> None:
    """Each answer carries its markers as stored, so the rows holding them were read."""
    nfc = unicodedata.normalize
    for name in ("edit", "read", "archive", "read-archived"):
        answer = run.steps[name].response.json()
        assert answer["name"] == nfc("NFC", FULL_NAME)
        assert answer["town"] == nfc("NFC", FULL_TOWN)
        assert answer["street"] == STREET
        assert answer["tax_id"] == TAX_ID
        assert [c["value"] for c in answer["contacts"]] == [PHONE_STORED, EMAIL]
        assert [c["note"] for c in answer["contacts"]] == [LONG_NOTE, EMAIL_NOTE]
    assert run.steps["read-archived"].response.json()["archived"] is True
    minimal = run.steps["read-minimal"].response.json()
    assert minimal["name"] == nfc("NFC", MIN_NAME)
    assert minimal["town"] is None and minimal["street"] is None and minimal["contacts"] == []
    assert [item["name"] for item in run.steps["list-one"].response.json()["items"]] == [
        nfc("NFC", ONE_NAME)
    ]
    many = [item["name"] for item in run.steps["list-many"].response.json()["items"]]
    assert len(many) == 4 and many[:2] == ["Gospodarstwo 1", "Gospodarstwo 2"], many
    assert many[-1] in {nfc("NFC", MIN_NAME), nfc("NFC", FULL_NAME)}, many


def read_in_worker_threads(run: Run) -> bool:
    """Whether engine records were made in a thread other than the test's own."""
    return any(r.thread != threading.get_ident() for r in engine_records(run.records))


# K-02: rows of other tables and of an engine built outside the app factory ------------------------


@pytest.fixture
def adhoc_row(pg: Postgres) -> Iterator[str]:
    """A row of a table no application store reads, written by the superuser's own connection,
    readable by the application role; dropped afterwards."""
    with pg.connect() as connection:
        connection.execute("CREATE SCHEMA eko312_probe")
        connection.execute("CREATE TABLE eko312_probe.held (value text NOT NULL)")
        connection.execute("INSERT INTO eko312_probe.held VALUES (%s)", (ADHOC_VALUE,))
        connection.execute("GRANT USAGE ON SCHEMA eko312_probe TO eko_app")
        connection.execute("GRANT SELECT ON eko312_probe.held TO eko_app")
    yield ADHOC_VALUE
    with pg.connect() as connection:
        connection.execute("DROP SCHEMA eko312_probe CASCADE")


ADHOC_READ = text("SELECT value FROM eko312_probe.held")


def outside_engine(pg: Postgres, monkeypatch: pytest.MonkeyPatch) -> Database:
    """An application engine built as `worker` and the seed build theirs: `Database.from_settings`
    over the process's settings, with no app factory involved."""
    with monkeypatch.context() as scoped:
        for name, value in pg.app_env().items():
            scoped.setenv(name, value)
        return Database.from_settings(load_settings(Settings))


def adhoc_reads(record: Recorder, database: Database) -> list[Any]:
    """The ad-hoc row by a scalar, a first-row and a full fetch."""
    found = []
    with database.engine.connect() as connection:
        found.append(record.step("adhoc-scalar", lambda: connection.execute(ADHOC_READ).scalar()))
        found.append(record.step("adhoc-first", lambda: connection.execute(ADHOC_READ).first()))
        found.append(record.step("adhoc-all", lambda: connection.execute(ADHOC_READ).all()))
    return found


@dataclass
class OtherTables:
    run: Run
    markers: dict[str, tuple[str, ...]]
    answers: dict[str, Any]


def login_in_steps(
    crm: Crm, record: Recorder, subject: str, roles: list[str], name: str
) -> tuple[Browser, tuple[str, ...]]:
    """A real login with its callback under the capture; returns the browser and the stored
    login-transaction values the callback reads back."""
    crm.stub.access_overrides = {"name": name}
    crm.stub.next_user = oidc_stub.User(sub=subject, client_roles=roles)
    browser = crm.open_browser(crm.app)
    start = browser.start_login()
    [(transaction_hash, state_hash, nonce_hash, verifier)] = crm.pg.rows(
        "SELECT transaction_hash, state_hash, nonce_hash, verifier FROM login_transaction"
    )
    callback = browser.at_identity_server(start)
    record.step(f"login-{subject}", lambda: browser.send("GET", callback))
    assert browser.session is not None, "the synthetic login made no session"
    return browser, (transaction_hash, state_hash, nonce_hash, *bytes_forms(bytes(verifier)))


def other_table_reads(
    crm: Crm, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> OtherTables:
    """K-02's scenario: the reps list, a visit read, an authenticated request's session read, a
    login's transaction read back, and the ad-hoc row through an engine built outside the app
    factory; every logger at DEBUG."""
    capture_every_logger(caplog)
    record = Recorder(caplog)
    _, transaction = login_in_steps(crm, record, REP_312, ["rep"], STAFF_NAME)
    manager, _ = login_in_steps(crm, record, MANAGER_312, ["manager"], "Synthetic Manager")
    crm.stub.access_overrides = {}
    rep = crm.login(REP_A, ["rep"])
    customer = ok(rep.send("POST", CUSTOMERS, json={"name": "Gospodarstwo Wizytowe"}), 201)
    visit = ok(
        rep.send(
            "POST",
            VISITS,
            json={
                "customer_id": customer.json()["id"],
                "start": {"date": "2026-11-30", "time": "10:00"},
                "end": {"date": "2026-11-30", "time": "11:00"},
                "own_address": OWN_ADDRESS,
            },
        ),
        201,
    ).json()["id"]
    [(session_hash, tokens)] = crm.pg.rows(
        "SELECT session_hash, tokens FROM app_session WHERE subject = %s", (MANAGER_312,)
    )
    reps = record.step("reps", lambda: ok(manager.send("GET", REPS)))
    read_visit = record.step("visit", lambda: ok(rep.send("GET", f"{VISITS}/{visit}")))
    database = outside_engine(crm.pg, monkeypatch)
    try:
        fetched = adhoc_reads(record, database)
    finally:
        database.dispose()
    assert_every_logger_at_debug()
    return OtherTables(
        record.run,
        {
            "staff": forms(STAFF_NAME),
            "visit": forms(OWN_ADDRESS),
            "session": (session_hash, MANAGER_312, *bytes_forms(bytes(tokens))),
            "transaction": transaction,
            "adhoc": forms(ADHOC_VALUE),
        },
        {"reps": reps, "visit": read_visit, "adhoc": fetched},
    )


# Which steps read each K-02 table's row.
TABLE_STEPS = {
    "staff": ("reps",),
    "visit": ("visit",),
    "session": ("reps",),
    "transaction": (f"login-{REP_312}",),
    "adhoc": ("adhoc-scalar", "adhoc-first", "adhoc-all"),
}
