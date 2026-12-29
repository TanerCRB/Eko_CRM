"""Record ownership (ADR-0003 addendum of EKO-3-01, sections 1 and 2; ACC-4, PRH-4).

The one place the rule lives: the caller value becomes a visibility scope, and creating a record
needs a creation scope. Every `data` function on an owned table takes one of them as a required
argument and applies it in the statement that selects or writes the rows (ADR-0003-C35), so a
record outside the scope is never loaded.
"""

import re
from dataclasses import dataclass

from app.domain.actions import CLOSING, ActionStatus
from app.domain.caller import Caller, Role


class NotPermitted(Exception):
    """The caller's roles do not grant the operation on owned records: HTTP 403."""


@dataclass(frozen=True)
class AllRecords:
    """Every record: a caller holding `manager`."""


@dataclass(frozen=True)
class OwnedBy:
    """The records whose owner is `subject`, compared byte-wise."""

    subject: str


VisibilityScope = AllRecords | OwnedBy


@dataclass(frozen=True)
class AuthoredBy:
    """The notes whose author is `subject`, compared byte-wise: the condition a note edit adds to
    the caller's note scope (ADR-0003-C46). It never widens a scope."""

    subject: str


@dataclass(frozen=True)
class OwnCustomer:
    """The condition a visit write adds to the own-records scope for a caller holding `rep`
    without `manager` (ADR-0003-C44, C45 as restated by EKO-3-07, G-10 A): the visit's customer's
    owner must be `subject` too. It never widens a scope."""

    subject: str


@dataclass(frozen=True)
class ActionOwner:
    """Who a new action's owner is (ACT-1, ADR-0003-C47): the caller's `subject`, or, when
    `of_customer`, the scope owner of the note's customer, read in the statement that inserts the
    action. Never a request value."""

    subject: str
    of_customer: bool


@dataclass(frozen=True)
class StatusChanger:
    """The condition a status change adds to the caller's action scope (ADR-0003-C48): when
    `owner_only`, the action's `owner_subject` must be `subject`. It never widens a scope."""

    subject: str
    owner_only: bool


@dataclass(frozen=True)
class ActionEditor:
    """The condition an edit adds to the caller's action scope (ADR-0003-C49): the action's owner
    and its author must both be `subject`. It never widens a scope."""

    subject: str


@dataclass(frozen=True)
class OwnedOrAuthored:
    """The selection the reminders read adds inside the caller's action scope (G-1 A of EKO-4-05):
    the actions whose owner or author is `subject`. It is not a visibility scope and never widens
    or replaces one."""

    subject: str


# ADR-0003 addendum of EKO-3-04 (Q-3 A): the OpenID Connect bound on `sub`, printable ASCII only.
OWNER_LIMIT = 255
OWNER_SUBJECT = re.compile(rf"[\x21-\x7e]{{1,{OWNER_LIMIT}}}")


def visibility_scope(caller: Caller) -> VisibilityScope:
    """`manager` reads every record; `rep` without `manager` reads only its own. Roles combine,
    so `rep` and `manager` reads every record (ADR-0003 *Roles*)."""
    if caller.has_manager_rights:
        return AllRecords()
    if Role.REP in caller.roles:
        return OwnedBy(caller.subject)
    raise NotPermitted


def creation_scope(caller: Caller) -> OwnedBy:
    """Creating needs `rep`; the new record's owner is the caller, never a request value."""
    if Role.REP not in caller.roles:
        raise NotPermitted
    return OwnedBy(caller.subject)


def reference_scope(caller: Caller) -> AllRecords | None:
    """The scope a create refused for a taken NIP looks the stored customer up under: every
    record for a caller holding `manager`, nothing for any other, so a rep's refusal is the same
    whoever owns that customer, the rep included (ADR-0003-C38, gate 1 of EKO-3-03)."""
    if caller.has_manager_rights:
        return AllRecords()
    return None


def visit_creation_scope(caller: Caller) -> OwnedBy:
    """Planning a visit needs `rep`, and the visit's owner is the caller (ADR-0003-C42). The
    customer the create names is looked up under this same scope, the caller's own records, for
    every caller, `manager` included: the visibility scope never decides which customer a visit
    may be planned for (ACC-5, ACC-7)."""
    return creation_scope(caller)


def visit_customer_condition(caller: Caller) -> OwnCustomer | None:
    """What a visit change, a visit cancel and a note on a visit also need, beyond the visit being
    the caller's own: for a caller holding `rep` without `manager`, that the visit's customer is
    its own too, so a rep never writes through a visit it keeps only as the previous owner of a
    reassigned customer (G-10 A). A caller holding `manager` is unchanged."""
    if caller.has_manager_rights:
        return None
    return OwnCustomer(caller.subject)


def refused_write_scope(caller: Caller) -> VisibilityScope:
    """The scope a write refused under the own-records scope is looked up under: the caller's
    visibility scope. A record it can still read, as the previous owner of a visit or as the owner
    of the visit's customer, is answered 403 `not permitted`; one it cannot read, the missing
    record's 404 (ADR-0003-C44, C45, C46 as restated by EKO-3-07, G-10 A)."""
    return visibility_scope(caller)


def visit_change_scope(caller: Caller) -> OwnedBy:
    """Changing a visit needs `rep`, and only the visit's owner changes it: the visit is selected
    under the caller's own records for every caller, `manager` included, so the visibility scope
    never decides which visit may be changed (ADR-0003-C44, ACC-5). A caller holding `manager`
    without `rep` is refused, also on a visit it owns."""
    return creation_scope(caller)


def not_permitted_scope(caller: Caller) -> AllRecords | None:
    """For a caller whose visibility scope is all records, the scope a customer a visit create
    names, refused for being outside its own records, is looked up under (gate 1 A-2 A of
    EKO-4-01), so a customer it can read is answered 403 `not permitted`, not the missing
    record's 404. Nothing for any other caller, which is never told whether such a customer
    exists. A refused visit or note write is looked up under `refused_write_scope`."""
    scope = visibility_scope(caller)
    return scope if isinstance(scope, AllRecords) else None


def visit_note_scope(caller: Caller) -> OwnedBy:
    """Writing a note on a visit needs `rep`, and the visit is selected under the caller's own
    records for every caller, `manager` included: the visibility scope never decides which visit a
    note may be written on (ADR-0003-C45, ACC-5, gate 1 G-1 A)."""
    return creation_scope(caller)


def note_scope(caller: Caller) -> VisibilityScope:
    """Reading a note, writing one on a customer, and the scope a note edit is judged under: the
    visibility scope, applied to the note's customer's owner, never to its visit's owner; for a
    rep without `manager`, a read also reaches a note it authored on a visit it owns, and a write
    never does (ADR-0003-C45, C46 as restated by EKO-3-07, G-7 A, G-10 A). A caller holding
    `manager`, with or without `rep`, reaches every customer; a rep without `manager` its own."""
    return visibility_scope(caller)


def note_authorship(caller: Caller) -> AuthoredBy:
    """Only a note's author changes it, whatever its roles: authorship, not role (ADR-0003-C46)."""
    return AuthoredBy(caller.subject)


def action_scope(caller: Caller) -> VisibilityScope:
    """Reading an action or its history, and the scope a status change or an edit is judged under:
    the visibility scope, applied to the action's customer's owner by join, never to the action's
    own `owner_subject` or its author (ADR-0003-C47, G-6 A, Q-A A)."""
    return visibility_scope(caller)


def action_owner(caller: Caller) -> ActionOwner:
    """A new action's owner (ACT-1): the caller, unless the token verified for this request holds
    `manager`; then the owner of the note's customer (ADR-0003-C47, G-3 A). The note an action is
    created from is selected under `note_scope` and `note_authorship`, so only its author creates
    one."""
    return ActionOwner(caller.subject, of_customer=caller.has_manager_rights)


def status_changer(caller: Caller, target: ActionStatus) -> StatusChanger:
    """The action's owner makes every glossary transition, whatever its roles; a caller holding
    `manager` that is not the owner only Done or Cancelled; any other caller inside the scope none
    (ADR-0003-C48, G-3 A, G-4 A)."""
    return StatusChanger(
        caller.subject, owner_only=not (caller.has_manager_rights and target in CLOSING)
    )


def action_editor(caller: Caller) -> ActionEditor:
    """Only a caller that is both the action's owner and its author edits it, whatever its roles
    (ADR-0003-C49, G-2 A, G-9 A)."""
    return ActionEditor(caller.subject)


def reminder_selection(caller: Caller) -> OwnedOrAuthored:
    """The caller's own actions for its reminders: those it owns or authored, whatever its roles
    (G-1 A); always applied inside `action_scope`, never instead of it."""
    return OwnedOrAuthored(caller.subject)


def owner_filter(raw: str) -> str | None:
    """A request's owner filter: a subject as sent, never trimmed, folded or normalised, so it is
    compared byte-wise; `""` is no filter (G-5 A). It is judged on its form alone, never on
    whether anyone holds that subject, and it only narrows a scope: it never becomes one."""
    if raw == "":
        return None
    if not OWNER_SUBJECT.fullmatch(raw):
        raise ValueError(f"not an owner subject: 1 to {OWNER_LIMIT} printable ASCII characters")
    return raw


def own_records(caller: Caller) -> OwnedBy:
    """What a request for the caller's own records narrows a visibility scope by (EKO-4-14, Issue
    #276): the caller's subject, never a request value. It never becomes or widens a scope."""
    return OwnedBy(caller.subject)


def reassignment_target(raw: str) -> str:
    """A reassignment's target as sent, judged on the owner form alone and compared byte-wise,
    never trimmed or folded. Whether a rep holds it is the copy's to say, in the writing
    transaction (G-5 A). The message never repeats the value."""
    if not OWNER_SUBJECT.fullmatch(raw):
        raise ValueError(f"not an owner subject: 1 to {OWNER_LIMIT} printable ASCII characters")
    return raw


def operator_creation_scope(subject: str) -> OwnedBy:
    """The creation scope of a customer the operator seed loads: owned by the subject the operator
    names, stored as received (ADR-0003 addendum of EKO-3-06, a declared deviation; C39). The
    subject is judged on the owner form alone, never on whether an account holds it, and no
    caller or role is involved. Only `app.seed` may call this."""
    if not OWNER_SUBJECT.fullmatch(subject):
        raise ValueError(f"not an owner subject: 1 to {OWNER_LIMIT} printable ASCII characters")
    return OwnedBy(subject)
