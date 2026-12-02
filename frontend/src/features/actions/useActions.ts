import { useEffect, useState } from "react";
import { listActions, listNoteActions } from "../../api/actions";

type ActionsResult = Awaited<ReturnType<typeof listActions>>;
export type ActionsState = { kind: "loading" } | ActionsResult;

// What a list of actions hangs from: the session (Follow-ups, G-12 A) or one note.
export type ActionsSource = { kind: "session" } | { kind: "note"; noteId: string };

// One read per attempt, kept with the request it answers, so a late answer to an older read never
// shows. The actions live here only, never in a global store or the browser's storage, and go
// with the screen (ADR-0005), as the notes in useNotes.ts.
export function useActions(source: ActionsSource): { state: ActionsState; reread: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ key: string; result: ActionsResult } | null>(null);
  const noteId = source.kind === "note" ? source.noteId : null;
  const key = `${noteId ?? "session"}|${String(attempt)}`;

  useEffect(() => {
    let current = true;
    const load = noteId === null ? listActions() : listNoteActions(noteId);
    void load.then((result) => {
      if (current) {
        setAnswer({ key: `${noteId ?? "session"}|${String(attempt)}`, result });
      }
    });
    return () => {
      current = false;
    };
  }, [noteId, attempt]);

  return {
    state: answer?.key === key ? answer.result : { kind: "loading" },
    reread: () => {
      setAttempt((count) => count + 1);
    },
  };
}
