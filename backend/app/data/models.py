"""Every mapped table is imported here, so Alembic's autogenerate and `alembic check` see it."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.data.base import Base

NIP_UNIQUE = "uq_customer_nip"
DATASET_KEY_UNIQUE = "uq_customer_dataset_key"


class SchemaRevisionLineage(Base):
    """The revisions from the base to the database's head; written only by migrate (revision 0002,
    ADR-0004 addendum 2026-10-29). No column default: no value read from the database clock."""

    __tablename__ = "schema_revision_lineage"

    # Collation "C": revision identifiers compare byte-wise.
    revision: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)


class AppSession(Base):
    """A server-side browser session (ADR-0003 *Browser flow*); every column is PD-S3 (ADR-0005).

    Revision 0003. No column default: every instant comes from the application's clock.
    """

    __tablename__ = "app_session"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # SHA-256 of the cookie's identifier; the identifier itself is never stored.
    session_hash: Mapped[str] = mapped_column(Text(collation="C"), unique=True)
    # The identity server's `sub`, compared exactly (ADR-0003 *Identifier the application stores*).
    subject: Mapped[str] = mapped_column(Text(collation="C"))
    # Access, refresh and ID token, sealed together by `auth` (AES-256-GCM).
    tokens: Mapped[bytes] = mapped_column(LargeBinary)
    access_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginTransaction(Base):
    """A login between its start and its callback (revision 0003). Personal data only in
    `client_key`, PD-S2 (ADR-0005, as extended by the EKO-2-05 addendum; revision 0019)."""

    __tablename__ = "login_transaction"
    __table_args__ = (Index("ix_login_transaction_client_key", "client_key", "created_at"),)

    # SHA-256 of the transaction cookie's identifier.
    transaction_hash: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    state_hash: Mapped[str] = mapped_column(Text(collation="C"))
    nonce_hash: Mapped[str] = mapped_column(Text(collation="C"))
    # The PKCE verifier, sealed by `auth`.
    verifier: Mapped[bytes] = mapped_column(LargeBinary)
    # A path of the single-page application; opaque identifiers only (ADR-0005).
    return_to: Mapped[str] = mapped_column(Text(collation="C"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    # HMAC-SHA256 of the client address the start came from, under a key derived from the session
    # key (EKO-2-05); null for a start with no known address and for rows before revision 0019.
    client_key: Mapped[str | None] = mapped_column(Text(collation="C"))


class StaffDisplayNameRow(Base):
    """The staff display-name copy (ADR-0003 *Staff display name* A, ADR-0003-C37); every column is
    PD-S3 (ADR-0005, as extended by the EKO-3-08 addendum). Revision 0006. Not an owned table.

    Written only by the login callback, in the transaction that creates the session; deleted only
    by the retention run. No column default: the instant comes from the application's clock.
    """

    __tablename__ = "staff_display_name"

    # The identity server's `sub`, stored as received and compared byte-wise.
    subject: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    # The verified access token's `name` in NFC, not trimmed; NULL when the token carries none.
    display_name: Mapped[str | None] = mapped_column(Text)
    # Whether that login's token held `rep`; it only selects the entries of the list of reps.
    is_rep: Mapped[bool] = mapped_column(Boolean)
    last_login_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class CustomerRow(Base):
    """A rep's customer (CUS-1, CUS-2); an owned table (ADR-0003 addendum of EKO-3-01). Revision
    0004. Read and changed only through `app.data.customers`, under a visibility scope.

    `id` is a UUIDv4 the application generates: no sequence, so a restore cannot make an
    identifier be issued twice (ADR-0005-C17).
    """

    __tablename__ = "customer"
    __table_args__ = (
        # Only the canonical ten digits (ADR-0002 *NIP uniqueness*).
        CheckConstraint("nip ~ '^[0-9]{10}$'", name="nip"),
        # Company-wide, NULLs distinct; revision 0007 (EKO-3-03). `app.data.customers` tells its
        # violation apart by this name.
        UniqueConstraint("nip", name=NIP_UNIQUE),
        # Revision 0008 (EKO-3-06): decides in the seed's insert whether a record is loaded.
        Index(DATASET_KEY_UNIQUE, "dataset_key", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # NFC, trimmed, at most 120 characters (ADR-0002, G-1 A); PD-C1.
    name: Mapped[str] = mapped_column(Text)
    # A code from a closed list, compared byte-wise (G-3 A).
    country: Mapped[str] = mapped_column(Text(collation="C"))
    # The creating rep's subject, stored as received and compared exactly (ADR-0003).
    owner_subject: Mapped[str] = mapped_column(Text(collation="C"), index=True)
    # Revision 0005 (EKO-3-02): the address and the tax identifier, NULL when not given (G-2 A).
    street: Mapped[str | None] = mapped_column(Text)
    postal_code: Mapped[str | None] = mapped_column(Text)
    town: Mapped[str | None] = mapped_column(Text)
    # Exactly as the dated TERYT file names them, Polish customers only (Q-4 A, C-3 A).
    voivodeship: Mapped[str | None] = mapped_column(Text)
    county: Mapped[str | None] = mapped_column(Text)
    # A Polish customer's NIP, ten digits; never a foreign value.
    nip: Mapped[str | None] = mapped_column(Text(collation="C"))
    # Any other customer's tax identifier as entered, trimmed and NFC.
    foreign_tax_id: Mapped[str | None] = mapped_column(Text)
    # Revision 0008 (EKO-3-06): a seeded record's key in the committed dataset, written only by
    # the operator seed; NULL for every customer a request creates. Not personal data.
    dataset_key: Mapped[str | None] = mapped_column(Text(collation="C"))
    # Revision 0009 (EKO-3-05, Q-4 B): when the customer was archived, NULL while it is active;
    # PD-C4. Set only from the application's clock, never by a column default (ADR-0002-C13).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomerContactRow(Base):
    """One phone or e-mail of a customer, reached only through its customer; it carries no owner
    of its own (ADR-0003 addendum of EKO-3-01). Revision 0004."""

    __tablename__ = "customer_contact"
    __table_args__ = (
        CheckConstraint("kind IN ('phone', 'email')", name="kind"),
        UniqueConstraint("customer_id", "position"),
        # At most one primary contact per customer, counted across kinds (CUS-1).
        Index(
            "uq_customer_contact_one_primary",
            "customer_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("customer.id"))
    # The contact's place in the order it was sent (G-6 A).
    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(Text(collation="C"))
    # A phone in E.164 form, or an e-mail address as entered and trimmed (CUS-8, G-3 A).
    value: Mapped[str] = mapped_column(Text(collation="C"))
    # Who the contact reaches; NULL when there is none (G-4 A).
    note: Mapped[str | None] = mapped_column(Text)
    is_primary: Mapped[bool] = mapped_column(Boolean)


class VisitRow(Base):
    """A planned visit (VIS-1 app side); an owned table whose owner is its own `owner_subject`,
    never its customer's (ADR-0003-C42). Revision 0010. Read and written only through
    `app.data.visits`, under a scope.

    `id` is a UUIDv4 the application generates: no sequence, identity or default, so a restore
    cannot make an identifier be issued twice (ADR-0006 *Visit identifiers are never reused*).
    No column holds Planned or Held: they are derived from `ends_at` at read time. Revision 0011
    (EKO-4-02) adds the stored Moved flag and Cancelled fact, each `false` for a row an `INSERT`
    does not name them in; revision 0017 (EKO-5-03) the stored Awaiting-decision state, likewise.
    """

    __tablename__ = "visit"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        # The day, week and all-visits lists: the owner's visits by start.
        Index("ix_visit_owner_subject_starts_at", "owner_subject", "starts_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # Exactly one customer (VIS-1); no cascading action (A-4 A), so no customer row is deleted
    # under a visit.
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("customer.id"), index=True)
    # The planning rep's subject, stored as received and compared exactly (ADR-0003).
    owner_subject: Mapped[str] = mapped_column(Text(collation="C"))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The visit's own address (PD-C2), trimmed NFC; NULL shows the customer's (G-8 A).
    own_address: Mapped[str | None] = mapped_column(Text)
    # Set by the first change of the start instant and never cleared (glossary "Moved"); PD-C4.
    moved: Mapped[bool] = mapped_column(Boolean, server_default=false())
    # Final once set (G-3 A); it outranks the clock when the state is derived. PD-C4.
    cancelled: Mapped[bool] = mapped_column(Boolean, server_default=false())
    # Revision 0017 (EKO-5-03): its event was found deleted in the calendar while the visit was
    # Planned; set only by the worker, never cleared by a change; it outranks the clock,
    # Cancelled outranks it. PD-C4.
    awaiting_decision: Mapped[bool] = mapped_column(Boolean, server_default=false())


class VisitCalendarTransferRow(Base):
    """A visit a reassignment moved to a new owner, due for the move of its calendar event
    (ADR-0006 *Reassignment (CUS-10)*, the EKO-3-07 addendum's ADR-0006-C27; G-4 A). Revision 0014.
    Not an owned table: written only inside a reassignment's scoped transaction, read by no
    operation until EKO-5-06. One row per visit, kept as first written: the owner whose calendar
    would hold the event. The new owner is the visit's current `owner_subject`, never stored here.
    No column holds a customer value; no column has a default the database evaluates.
    """

    __tablename__ = "visit_calendar_transfer"

    # No cascading action: nothing in the schema deletes a mark with its visit.
    visit_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("visit.id"), primary_key=True)
    # The visit's `owner_subject` before the reassignment, stored as it was; PD-C4 (ADR-0005-C27).
    from_owner_subject: Mapped[str] = mapped_column(Text(collation="C"))
    # The reassignment's instant, from the application's clock (ADR-0002-C13); PD-C4.
    reassigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NoteRow(Base):
    """A note on a visit or a customer (NOT-1, NOT-2); an owned table whose owner is its customer's
    owner, applied by join: it stores no owner of its own (ADR-0003-C45). Revision 0012. Read and
    written only through `app.data.notes`, under a scope.

    `id` is a UUIDv4 the application generates (ADR-0006). No column has a default: the creation
    instant comes from the application's clock (ADR-0002-C13), the mark from the caller.
    """

    __tablename__ = "note"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # Never null, no cascading action: erasure finds every note by customer (ADR-0005-C14).
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("customer.id"), index=True)
    # NULL for a customer-level note; no cascading action, so no visit change removes a note.
    visit_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("visit.id"), index=True)
    # The writing caller's subject, stored as received and compared exactly (ADR-0003).
    author_subject: Mapped[str] = mapped_column(Text(collation="C"))
    # Trimmed NFC, at most 10 000 characters (G-3 A, G-9 A); PD-C3.
    text: Mapped[str] = mapped_column(Text)
    # Whether the token verified for the writing request held `manager` (G-7 A); shown only.
    by_manager: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# The glossary's action statuses (ACT-2), as stored; `app.domain.actions` names them.
_ACTION_STATUSES = "'to_do', 'in_progress', 'done', 'cancelled'"


class ActionRow(Base):
    """An action created from a note (ACT-1); an owned table whose scope owner is its customer's
    owner, applied by join (ADR-0003-C47). `owner_subject` is the ACT-1 owner: it decides who
    changes the action and never who reads it. Revision 0013. Read and written only through
    `app.data.actions`, under a scope.

    `id` is a UUIDv4 the application generates (ADR-0006). No column has a default: the creation
    instant comes from the application's clock (ADR-0002-C13), the owner, author and mark from the
    caller. Overdue has no column: it is computed when the action is read (ACT-3).
    """

    __tablename__ = "action"
    __table_args__ = (CheckConstraint(f"status IN ({_ACTION_STATUSES})", name="status"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # Never null, no cascading action: erasure finds every action by its note (ADR-0005-C14).
    note_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("note.id"), index=True)
    # The note's customer, read in the inserting statement; never a request value.
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("customer.id"), index=True)
    # Both stored as received and compared exactly (ADR-0003).
    owner_subject: Mapped[str] = mapped_column(Text(collation="C"))
    author_subject: Mapped[str] = mapped_column(Text(collation="C"))
    # Trimmed NFC, at most 1 000 characters (G-10 A); PD-C3.
    description: Mapped[str] = mapped_column(Text)
    # A Europe/Warsaw calendar date with no time of day; NULL when none (ADR-0002 *Now, today*).
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text(collation="C"))
    # Whether the token verified for the creating request held `manager`; shown only.
    by_manager: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ActionStatusChangeRow(Base):
    """One accepted status change of an action (ACT-2), reached only through its action; an owned
    table under its action's scope (ADR-0003-C47). Revision 0013. A refused change writes none.

    `position` orders one action's changes as they were recorded, so two changes at the same
    instant keep their order; it is computed in the inserting statement, never by a sequence.
    """

    __tablename__ = "action_status_change"
    __table_args__ = (
        CheckConstraint(f"from_status IN ({_ACTION_STATUSES})", name="from_status"),
        CheckConstraint(f"to_status IN ({_ACTION_STATUSES})", name="to_status"),
        UniqueConstraint("action_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # Never null, no cascading action: erasure finds every change by its action (ADR-0005-C14).
    action_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("action.id"))
    position: Mapped[int] = mapped_column(Integer)
    from_status: Mapped[str] = mapped_column(Text(collation="C"))
    to_status: Mapped[str] = mapped_column(Text(collation="C"))
    # The changing caller's subject, stored as received and compared exactly (ADR-0003).
    changer_subject: Mapped[str] = mapped_column(Text(collation="C"))
    # Whether the token verified for the changing request held `manager`; shown only.
    by_manager: Mapped[bool] = mapped_column(Boolean)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# The stored link states (`app.domain.calendar_link.LinkState`); revision 0016 adds `held_unused`.
_LINK_STATES = "'linked', 'access_lost', 'unlinked', 'held_unused'"
# The job kinds of the queue; revision 0016 (EKO-5-02) adds the three visit jobs, revision 0017
# (EKO-5-03) the page-open read, revision 0018 (EKO-5-05) the relink comparison.
_JOB_KINDS = (
    "'revoke_link', 'create_event', 'update_event', 'delete_event', 'read_calendar', 'compare_link'"
)
# The event record's states (`app.domain.calendar_events.EventState`).
_EVENT_STATES = "'pending', 'confirmed', 'deleted', 'removal_not_carried_out'"


class CalendarLinkRow(Base):
    """A staff member's calendar link (ADR-0006 *Token storage*; EKO-5-01). Revision 0015. Not an
    owned table (the EKO-5-01 addenda, Q-A6 A): every function serving a request on it takes the
    caller's subject. Read and written only through `app.data.calendar_links`.

    The five items of *Token storage* and nothing else: the subject, the provider's refresh
    token sealed under the token key (`token`), the granted scope, the state, and the instants the
    link was made, last used successfully and lost. `id` is the record identifier a job names the
    link by (ADR-0006 *Background work*). No provider column (Q-A2 A); no retry state (Q-A4 A).
    """

    __tablename__ = "calendar_link"
    __table_args__ = (CheckConstraint(f"state IN ({_LINK_STATES})", name="state"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # At most one link per staff member (ADR-0006 *Who links*); PD-S3.
    owner_subject: Mapped[str] = mapped_column(Text(collation="C"), unique=True)
    # AES-256-GCM ciphertext; NULL once a refused refresh deleted it. PD-S3.
    token: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Not personal data.
    granted_scope: Mapped[str] = mapped_column(Text(collation="C"))
    state: Mapped[str] = mapped_column(Text(collation="C"))
    # Instants from the application's clock (ADR-0002-C13); PD-S3.
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lost_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CalendarLinkTransactionRow(Base):
    """A link between its start and its completion (ADR-0006 *Binding to the rep's own
    session*; EKO-5-01). Revision 0015. Single use; deleted at completion and no later than 10
    minutes after it was created. Not an owned table. Every column but `id` is PD-S3.
    """

    __tablename__ = "calendar_link_transaction"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    owner_subject: Mapped[str] = mapped_column(Text(collation="C"), index=True)
    # SHA-256 of the starting session's identifier, as `app_session.session_hash` holds it.
    session_hash: Mapped[str] = mapped_column(Text(collation="C"))
    # SHA-256 of the OAuth `state`; the value itself is never stored.
    state_hash: Mapped[str] = mapped_column(Text(collation="C"), unique=True)
    # The PKCE verifier, sealed under the token key.
    verifier: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class BackgroundJobRow(Base):
    """The worker's job queue in the application database (ADR-0006 *Background work*; the
    EKO-5-01 ADR-0006 addendum draft, section 4). Revision 0015. A job names the record it
    concerns by identifier and holds its retry schedule; never a token, a provider message or a
    customer value. Taken with `FOR UPDATE SKIP LOCKED`.
    """

    __tablename__ = "background_job"
    __table_args__ = (
        CheckConstraint(f"kind IN ({_JOB_KINDS})", name="kind"),
        # One revocation job per link.
        Index(
            "uq_background_job_revoke_link",
            "record_id",
            unique=True,
            postgresql_where=text("kind = 'revoke_link'"),
        ),
        # Revision 0016: one place per position in an event record's queue.
        Index(
            "uq_background_job_record_position",
            "record_id",
            "position",
            unique=True,
            postgresql_where=text("position IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(Text(collation="C"))
    # The record the job concerns: for `revoke_link`, `read_calendar` (revision 0017) and
    # `compare_link` (revision 0018), `calendar_link.id`; for a visit job, `calendar_event.id`
    # (revision 0016).
    record_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    attempts: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Revision 0016: a visit job's place in its event record's queue, computed in the inserting
    # statement under the record's lock, never by a sequence; NULL for a link job.
    position: Mapped[int | None] = mapped_column(Integer)


class CalendarEventRow(Base):
    """The record of a visit's event in its owner's calendar (ADR-0006 *Background work*, *The
    event record comes first*; the EKO-5-02 addendum draft, section 2). Revision 0016. Not an
    owned table and serving no request: written by `app.data.visits` and `app.data.customers` in
    the visit change's own transaction, before the first attempt, through
    `app.data.calendar_events`; read and changed by the worker. No column holds a customer value,
    event content or a provider message; no column has a default the database evaluates.
    """

    __tablename__ = "calendar_event"
    __table_args__ = (CheckConstraint(f"state IN ({_EVENT_STATES})", name="state"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    # No cascading action: nothing in the schema deletes a record with its visit (G-4 A).
    visit_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("visit.id"), index=True)
    # The owner in whose calendar the event is created; PD-C4, in the reference set (ADR-0005-C21).
    owner_subject: Mapped[str] = mapped_column(Text(collation="C"), index=True)
    # Chosen before the first attempt and kept across the create's retries (ADR-0006 *Event
    # content*, `id`; the 2026-10-29 addendum, Q-01).
    event_id: Mapped[str] = mapped_column(Text(collation="C"), unique=True)
    state: Mapped[str] = mapped_column(Text(collation="C"))
    # When a create of this identifier was last handed to the provider: a create sent and never
    # answered still makes a later deletion read again (ADR-0006 *Answers that end a job*).
    create_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The last synchronised start and end (the 2026-10-29 addendum, R-11).
    synced_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The `updated` instant the provider returned for the application's last write.
    written_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The start and end an update is sending, kept from before the request until its outcome is
    # recorded: a read-back holding them is the application's own write whose answer was lost
    # (EKO-5-02 fix round 1, R-01).
    sending_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sending_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class VisitCalendarSyncRow(Base):
    """A visit's Unsynchronised flag, outside the visit table (the EKO-5-02 addendum draft,
    section 2; Q-A2 A). Revision 0016. Not an owned table: set and cleared only by the worker,
    returned by the visit's own scoped read; a visit with no row is not flagged. PD-C4.
    """

    __tablename__ = "visit_calendar_sync"

    # No cascading action: nothing in the schema deletes the flag with its visit.
    visit_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("visit.id"), primary_key=True)
    unsynchronised: Mapped[bool] = mapped_column(Boolean)


__all__ = [
    "ActionRow",
    "ActionStatusChangeRow",
    "AppSession",
    "BackgroundJobRow",
    "Base",
    "CalendarEventRow",
    "CalendarLinkRow",
    "CalendarLinkTransactionRow",
    "CustomerContactRow",
    "CustomerRow",
    "LoginTransaction",
    "NoteRow",
    "SchemaRevisionLineage",
    "StaffDisplayNameRow",
    "VisitCalendarSyncRow",
    "VisitCalendarTransferRow",
    "VisitRow",
]
