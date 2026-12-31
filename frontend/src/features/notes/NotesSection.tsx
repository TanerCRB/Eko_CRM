import { useId, useRef, useState } from "react";
import { addCustomerNote, addVisitNote, editNote, type Note, type NoteInput } from "../../api/notes";
import { Button } from "../../components/Button";
import { EmptyState } from "../../components/EmptyState";
import { NoteCard } from "../../components/NoteCard";
import { NoteActions } from "../actions/NoteActions";
import { messages } from "../../i18n/pl";
import { useUnsavedText } from "../../routing/unsaved";
import { formatInstant } from "../../time/warsaw";
import { NoteForm, type DraftUpdate, type NoteDraft, type RefusalTexts } from "./NoteForm";
import { useNotes, type NotesOwner, type NotesState } from "./useNotes";

interface NotesSectionProps {
  owner: NotesOwner;
  // Whether this screen offers the add form; the server still decides every add (ADR-0003-C45).
  canAdd: boolean;
  // Bumped by the screen when it changed these notes' actions elsewhere (an archive, EKO-4-06 R-01).
  actionsRevision?: number;
  // Bumped by the screen each time it shows this section again, so the list is read again.
  showing?: number;
}

// Each refused write has its own text: 403 `not permitted`, not found, and a failure (K-07); the
// 422 is shown at the text field by the form.
const EDIT_REFUSALS: RefusalTexts = {
  notPermitted: messages.note.editNotPermitted,
  notFound: messages.note.editNotFound,
  failed: messages.note.saveFailed,
};

const ADD_REFUSALS: Record<NotesOwner["kind"], RefusalTexts> = {
  visit: {
    notPermitted: messages.note.addRefusedOnVisit,
    notFound: messages.note.visitNotFound,
    failed: messages.note.saveFailed,
  },
  customer: {
    notPermitted: messages.note.addRefusedOnCustomer,
    notFound: messages.note.customerNotFound,
    failed: messages.note.saveFailed,
  },
};

function add(owner: NotesOwner, input: NoteInput) {
  return owner.kind === "visit"
    ? addVisitNote(owner.visitId, input)
    : addCustomerNote(owner.customerId, input);
}

// On a customer's list a note says what it hangs from, by its visit identifier alone (Q-F A).
function contextOf(owner: NotesOwner, note: Note): string | undefined {
  if (owner.kind === "visit") {
    return undefined;
  }
  return note.visit_id === null ? messages.note.onCustomer : messages.note.onVisit;
}

// `opening` tells one opening of a note's edit from a later one, so a save's late answer reaches
// only the edit it was sent from, never one opened again after Cancel or a prune (EKO-4-09 R-01).
// `original` is the text the edit started from, so an edit that changed nothing is not unsaved.
type HeldDraft = NoteDraft & { opening: number; original: string };
type Drafts = ReadonlyMap<string, HeldDraft>;

// The open edits the latest answer still allows: one per note id it lists as the caller's own; a
// list answered 404 keeps none, and a failed read, which says nothing about the notes, keeps them
// all (ADR-0003-C46, EKO-4-09 K-05).
function keptFor(drafts: Drafts, answer: Exclude<NotesState, { kind: "loading" }>): Drafts {
  if (answer.kind === "failed") {
    return drafts;
  }
  const own = new Set(
    answer.kind === "listed"
      ? answer.notes.filter((note) => note.authored_by_caller).map((note) => note.id)
      : [],
  );
  const kept = new Map([...drafts].filter(([id]) => own.has(id)));
  return kept.size === drafts.size ? drafts : kept;
}

// The notes of one visit or one customer, newest first exactly as the server answers them (G-10 A),
// with the add form where the screen offers it and an edit only on a note whose answer says the
// caller wrote it (`authored_by_caller`, D-1 Q-E A), never from the session's roles. After a
// write the list is read again, so what is shown is always the server's. Each open edit is held
// here by its note's id, so it outlives the list's unmount after a failed re-read and a save of
// another note (EKO-4-09, G-2 A); it lives in this screen's memory only and leaves with it, after
// the user was asked (EKO-4-13). While a re-read is pending the last list stays, and no edit can be
// opened on it: it may still show a just saved note's old text, which a new edit would bring back.
export function NotesSection({ owner, canAdd, actionsRevision = 0, showing = 0 }: NotesSectionProps) {
  const { state, rereading, reread } = useNotes(owner, showing);
  const [drafts, setDrafts] = useState<Drafts>(() => new Map());
  const [judged, setJudged] = useState<NotesState | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [noticeShowing, setNoticeShowing] = useState(showing);
  const openings = useRef(0);
  const headingId = useId();
  useUnsavedText([...drafts.values()].some((draft) => draft.text !== draft.original));

  // Shown again, the section starts without the last write's notice.
  if (showing !== noticeShowing) {
    setNoticeShowing(showing);
    setNotice(null);
  }

  // Each new answer drops the edits it no longer allows, before anything of it is shown.
  if (state.kind !== "loading" && state !== judged) {
    setJudged(state);
    setDrafts((current) => keptFor(current, state));
  }

  function saved(text: string) {
    setNotice(text);
    reread();
  }

  function close(noteId: string, opening: number) {
    setDrafts((current) => {
      if (current.get(noteId)?.opening !== opening) {
        return current;
      }
      const rest = new Map(current);
      rest.delete(noteId);
      return rest;
    });
  }

  function updateOf(noteId: string, opening: number): DraftUpdate {
    return (change) => {
      setDrafts((current) => {
        const draft = current.get(noteId);
        return draft?.opening !== opening
          ? current
          : new Map(current).set(noteId, { ...change(draft), opening, original: draft.original });
      });
    };
  }

  function card(note: Note) {
    const draft = note.authored_by_caller ? drafts.get(note.id) : undefined;
    if (draft !== undefined) {
      return (
        <NoteForm
          label={messages.note.text}
          submitLabel={messages.note.save}
          refusals={EDIT_REFUSALS}
          send={(input) => editNote(note.id, input)}
          onSaved={() => {
            close(note.id, draft.opening);
            saved(messages.note.edited);
          }}
          onCancel={() => {
            close(note.id, draft.opening);
          }}
          held={{ draft, update: updateOf(note.id, draft.opening) }}
        />
      );
    }
    const action = note.authored_by_caller ? (
      <Button
        variant="ghost"
        disabled={rereading}
        label={messages.note.editOn(formatInstant(note.created_at))}
        onClick={() => {
          setNotice(null);
          openings.current += 1;
          const opening = openings.current;
          setDrafts((current) =>
            new Map(current).set(note.id, {
              text: note.text,
              original: note.text,
              busy: false,
              refusal: null,
              opening,
            }),
          );
        }}
      />
    ) : undefined;
    return (
      <NoteCard
        authorName={note.author_name}
        createdAt={note.created_at}
        text={note.text}
        byManager={note.by_manager}
        context={contextOf(owner, note)}
        action={action}
      />
    );
  }

  return (
    <section className="notes" aria-labelledby={headingId}>
      <h2 id={headingId}>{messages.note.title}</h2>
      {notice === null ? null : (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {canAdd ? (
        <NoteForm
          label={messages.note.newNote}
          submitLabel={messages.note.add}
          refusals={ADD_REFUSALS[owner.kind]}
          send={(input) => add(owner, input)}
          onSaved={() => {
            saved(messages.note.added);
          }}
        />
      ) : null}
      {state.kind === "loading" ? <p role="status">{messages.loading}</p> : null}
      {state.kind === "failed" ? (
        <div role="alert" className="form-alert">
          <p>{messages.note.loadFailed}</p>
          <Button label={messages.note.retry} onClick={reread} />
        </div>
      ) : null}
      {state.kind === "notFound" ? (
        <p role="alert" className="form-alert">
          {owner.kind === "visit" ? messages.note.visitNotFound : messages.note.customerNotFound}
        </p>
      ) : null}
      {state.kind === "listed" && state.notes.length === 0 ? (
        <EmptyState title={messages.note.emptyTitle} explanation={messages.note.emptyExplanation} />
      ) : null}
      {state.kind === "listed" && state.notes.length > 0 ? (
        <ol className="note-list" aria-label={messages.note.list} aria-busy={rereading}>
          {state.notes.map((note) => (
            <li key={note.id}>
              {card(note)}
              <NoteActions note={note} revision={actionsRevision + showing} />
            </li>
          ))}
        </ol>
      ) : null}
    </section>
  );
}
