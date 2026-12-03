import { useId, useState } from "react";
import { addCustomerNote, addVisitNote, editNote, type Note, type NoteInput } from "../../api/notes";
import { Button } from "../../components/Button";
import { EmptyState } from "../../components/EmptyState";
import { NoteCard } from "../../components/NoteCard";
import { NoteActions } from "../actions/NoteActions";
import { messages } from "../../i18n/pl";
import { formatInstant } from "../../time/warsaw";
import { NoteForm, type RefusalTexts } from "./NoteForm";
import { useNotes, type NotesOwner } from "./useNotes";

interface NotesSectionProps {
  owner: NotesOwner;
  // Whether this screen offers the add form; the server still decides every add (ADR-0003-C45).
  canAdd: boolean;
  // Bumped by the screen when it changed these notes' actions elsewhere (an archive, EKO-4-06 R-01).
  actionsRevision?: number;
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

// The notes of one visit or one customer, newest first exactly as the server answers them (G-10 A),
// with the add form where the screen offers it and an edit only on a note whose answer says the
// caller wrote it (`authored_by_caller`, D-1 Q-E A), never from the session's roles. After a
// write the list is read again, so what is shown is always the server's.
export function NotesSection({ owner, canAdd, actionsRevision = 0 }: NotesSectionProps) {
  const { state, reread } = useNotes(owner);
  const [editing, setEditing] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const headingId = useId();

  function saved(text: string) {
    setEditing(null);
    setNotice(text);
    reread();
  }

  function card(note: Note) {
    if (editing === note.id) {
      return (
        <NoteForm
          label={messages.note.text}
          submitLabel={messages.note.save}
          initialText={note.text}
          refusals={EDIT_REFUSALS}
          send={(input) => editNote(note.id, input)}
          onSaved={() => {
            saved(messages.note.edited);
          }}
          onCancel={() => {
            setEditing(null);
          }}
        />
      );
    }
    const action = note.authored_by_caller ? (
      <Button
        variant="ghost"
        label={messages.note.editOn(formatInstant(note.created_at))}
        onClick={() => {
          setNotice(null);
          setEditing(note.id);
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
        <ol className="note-list" aria-label={messages.note.list}>
          {state.notes.map((note) => (
            <li key={note.id}>
              {card(note)}
              <NoteActions note={note} revision={actionsRevision} />
            </li>
          ))}
        </ol>
      ) : null}
    </section>
  );
}
