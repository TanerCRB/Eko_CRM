import { useId, useState } from "react";
import type { Note } from "../../api/notes";
import { Button } from "../../components/Button";
import { messages } from "../../i18n/pl";
import { formatInstant } from "../../time/warsaw";
import { ActionForm } from "./ActionForm";
import { ActionsList } from "./ActionsList";
import { useRemindersWritten } from "./remindersContext";
import { useActions } from "./useActions";

// The actions of one note, read only when asked for, as the customer's notes are (EKO-4-03
// A-F02), with the one-action form on a note the answer says the caller wrote
// (`authored_by_caller`), never decided from the session's roles; the server decides every create
// (ADR-0003-C47). After a write the list and the reminders are read again (EKO-4-05 K-07), so what
// is shown is always the server's.
export function NoteActions({ note }: { note: Note }) {
  const [shown, setShown] = useState(false);
  const regionId = useId();
  const when = formatInstant(note.created_at);
  return (
    <div className="note-actions">
      <Button
        variant="ghost"
        label={shown ? messages.action.hideForNote(when) : messages.action.showForNote(when)}
        aria-expanded={shown}
        aria-controls={regionId}
        onClick={() => {
          setShown((open) => !open);
        }}
      />
      <div id={regionId}>{shown ? <NoteActionsRegion note={note} /> : null}</div>
    </div>
  );
}

function NoteActionsRegion({ note }: { note: Note }) {
  const { state, reread, refresh } = useActions({ kind: "note", noteId: note.id });
  const [notice, setNotice] = useState<string | null>(null);
  const remindersWritten = useRemindersWritten();

  // Reached only on a write the server accepted; a refusal never calls it.
  function saved(text: string) {
    setNotice(text);
    reread();
    remindersWritten();
  }

  return (
    <section className="note-actions-region" aria-label={messages.action.noteList}>
      {notice === null ? null : (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      {note.authored_by_caller ? (
        <ActionForm
          noteId={note.id}
          onCreated={() => {
            saved(messages.action.added);
          }}
        />
      ) : null}
      <ActionsList
        state={state}
        reread={reread}
        refresh={refresh}
        label={messages.action.noteList}
        empty={{
          title: messages.action.noteEmptyTitle,
          explanation: messages.action.noteEmptyExplanation,
        }}
        notFound={messages.action.noteNotFound}
        onChanged={() => {
          saved(messages.action.statusChanged);
        }}
      />
    </section>
  );
}
