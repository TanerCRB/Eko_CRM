"""EKO-3-09 K-02, QA (ADR-0002 addendum draft of EKO-3-09, A-4 B, G-9 A, G-12 A): the CUS-7
equality is decided in the lookup's one statement, by `casefold()` under `pg_unicode_fast` on
both the stored and the sent side, and the edit's "already held" judgement uses the same rule.

Why a structural check: two mutations the criterion names are invisible to every runtime test,
because they fold this data alike. An ICU collation instead of `pg_unicode_fast` gives the same
full case folding on Polish and German text (a behaviour-equivalent mutation, EKO-3-09/M-10),
and a sent value folded in Python agrees with PostgreSQL's folding wherever the stored side is
folded too. ADR-0002 fixes the mechanism, not only the result, so the mechanism is read here
from the SQL the statement compiles to, with no database.

Every value is synthetic (ADR-0005).
"""

import re
import uuid

from sqlalchemy import create_engine
from sqlalchemy.sql import ClauseElement

from app.data import customers as data
from app.domain.customers import Address, Contact, ContactKind, Customer, CustomerDraft
from app.domain.ownership import AllRecords, OwnedBy

PHONE = "+48601309951"
EMAIL = "Folded-QA@Farm.example.invalid"
NAME = "Gospodarstwo Großmann"
TOWN = "Großdorf"
# A bind parameter as the application's psycopg dialect renders it.
BIND = r"%\([a-z_]+_\d+\)s(?:::VARCHAR)?"


def saved() -> Customer:
    contacts = (
        Contact(ContactKind.PHONE, PHONE, None, False),
        Contact(ContactKind.EMAIL, EMAIL, None, False),
    )
    return Customer(uuid.uuid4(), NAME, "PL", contacts, Address(town=TOWN), archived=False)


# The application's driver dialect; creating the engine opens no connection.
DIALECT = create_engine("postgresql+psycopg://").dialect


def compiled(statement: ClauseElement) -> str:
    return str(statement.compile(dialect=DIALECT))


def folded_on_both_sides(sql: str, column: str) -> bool:
    stored = re.escape(f"casefold({column} COLLATE pg_unicode_fast)")
    pattern = rf"{stored} = casefold\({BIND} COLLATE pg_unicode_fast\)"
    return re.search(pattern, sql) is not None


def lookup_sql() -> str:
    statement = data._likely_duplicates(OwnedBy("synthetic-qa-subject"), saved(), None)
    assert statement is not None
    return compiled(statement)


def test_eko309_qa_k02_name_town_and_email_are_folded_on_both_sides_in_the_lookup() -> None:
    sql = lookup_sql()
    for column in ("customer.name", "customer.town", "customer_contact.value"):
        assert folded_on_both_sides(sql, column), f"{column} not folded on both sides: {sql}"
    assert "lower(" not in sql.lower().replace("casefold(", "")
    assert "icu" not in sql.lower()


def test_eko309_qa_k02_contrast_the_phone_is_compared_unfolded_on_its_stored_form() -> None:
    sql = lookup_sql()
    assert re.search(rf"customer_contact\.value = {BIND}\)", sql), sql
    # Exactly one folded contact comparison per sent e-mail; the phone has none.
    assert sql.count("casefold(customer_contact.value COLLATE pg_unicode_fast)") == 2, sql


def test_eko309_qa_k02_no_sent_value_is_written_into_the_lookups_sql_text() -> None:
    sql = lookup_sql()
    for value in (PHONE, EMAIL, NAME, TOWN, PHONE.removeprefix("+48"), EMAIL.casefold()):
        assert value not in sql, value


def test_eko309_qa_k02_the_held_judgement_folds_by_the_same_rule_g12_a() -> None:
    draft = CustomerDraft(NAME, "PL", saved().contacts, Address(town=TOWN))
    place = compiled(data._held_place(draft))
    assert folded_on_both_sides(place, "old.name"), place
    assert folded_on_both_sides(place, "old.town"), place
    contacts = compiled(data._held_contacts(AllRecords(), uuid.uuid4(), saved().contacts))
    assert folded_on_both_sides(contacts, "customer_contact.value"), contacts
    assert re.search(rf"customer_contact\.value = {BIND}\)", contacts), contacts
