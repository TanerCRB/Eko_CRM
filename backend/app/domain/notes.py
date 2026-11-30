"""Notes as the brief defines them (NOT-1, NOT-2, glossary *Note*) and the rules gate 1 of EKO-4-03
fixed (G-1 A to G-10 A; Q-A, Q-E, Q-F A; ADR-0003-C45, C46).

A note belongs to exactly one customer and, when written on a visit, to that visit as well. Its
author, creation instant and manager mark are facts of the moment it was written and never change;
an edit changes its text only. The text is trimmed at both ends and stored as Unicode NFC, its
inside kept as sent; it is never interpreted as markup. A rule that refuses a value raises
`ValueError` with a fixed message that never repeats the value (ADR-0005 PD-C3).
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from app.domain.caller import Caller
from app.domain.customers import NFC_COMPOSITION_LIMIT, stored_text

# G-3 A: counted on the trimmed NFC form.
NOTE_TEXT_LIMIT = 10_000
# Checked on the text as sent, before trimming and NFC (the ADR-0003 gate-2 rule of 2026-11-17).
NOTE_TEXT_RAW_LIMIT = NFC_COMPOSITION_LIMIT * NOTE_TEXT_LIMIT


class NoteNotFound(Exception):
    """No note with this identifier is inside the caller's note scope: missing and not visible are
    the same answer (ADR-0003-C45, C46)."""


class NotEdited(Enum):
    """Why an edit wrote nothing once its body passed, asked under the same note scope: the note
    is outside it or exists nowhere, or it is inside it and the caller did not author it."""

    MISSING = "missing"
    NOT_AUTHOR = "not author"


def note_text(raw: str) -> str:
    """Trimmed, then NFC; required and at most `NOTE_TEXT_LIMIT` characters (G-3 A, G-9 A)."""
    text = stored_text(raw.strip())
    if not text:
        raise ValueError("a text is required")
    if len(text) > NOTE_TEXT_LIMIT:
        raise ValueError(f"at most {NOTE_TEXT_LIMIT} characters")
    return text


def manager_mark(caller: Caller) -> bool:
    """Set exactly when the token verified for the writing request held `manager` (G-7 A). Shown
    only: no decision ever reads it (ADR-0003-C45)."""
    return caller.has_manager_rights


@dataclass(frozen=True)
class NoteDraft:
    """A note as a create writes it: its text, and the facts of the moment of writing taken from
    the verified caller and the injected clock, never from the request."""

    text: str
    by_manager: bool
    created_at: datetime

    def __post_init__(self) -> None:
        if self.created_at.utcoffset() is None:
            raise ValueError("an instant needs its offset")


@dataclass(frozen=True)
class Note:
    """A note as stored, with its author's display name as the copy holds it, or none (G-8 A)."""

    id: UUID
    customer_id: UUID
    visit_id: UUID | None
    author_subject: str
    text: str
    by_manager: bool
    created_at: datetime
    author_name: str | None


@dataclass(frozen=True)
class ShownNote:
    """A note as answered to one caller: whether that caller authored it, and never the author's
    subject (Q-E A)."""

    note: Note
    authored_by_caller: bool


def shown(note: Note, caller: Caller) -> ShownNote:
    return ShownNote(note, note.author_subject == caller.subject)
