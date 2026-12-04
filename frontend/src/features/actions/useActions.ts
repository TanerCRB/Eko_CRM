import { useEffect, useState } from "react";
import { listActions, listNoteActions } from "../../api/actions";

type ActionsResult = Awaited<ReturnType<typeof listActions>>;
export type ActionsState = { kind: "loading" } | ActionsResult;

// What a list of actions hangs from: the session (Follow-ups, G-12 A) or one note.
export type ActionsSource = { kind: "session" } | { kind: "note"; noteId: string };

interface Request {
  attempt: number;
  // Whether the last answer stays shown until this attempt's answer arrives.
  keepShown: boolean;
}

interface Answer {
  source: string;
  attempt: number;
  revision: number;
  result: ActionsResult;
}

// One read per attempt, kept with the request it answers, so a late answer to an older read never
// shows. `reread` shows loading until it is answered; `refresh` keeps the last answer on screen
// meanwhile, so the cards stay mounted and keep what they show (a refusal's message, R-01). The
// actions live here only, never in a global store or the browser's storage (ADR-0005). A new
// `revision` from the screen, a change made elsewhere to these actions, reads them as `reread` does.
export function useActions(
  source: ActionsSource,
  revision = 0,
): {
  state: ActionsState;
  reread: () => void;
  refresh: () => void;
} {
  const [request, setRequest] = useState<Request>({ attempt: 0, keepShown: false });
  const [answer, setAnswer] = useState<Answer | null>(null);
  const noteId = source.kind === "note" ? source.noteId : null;
  const sourceKey = noteId ?? "session";
  const { attempt } = request;

  useEffect(() => {
    let current = true;
    const load = noteId === null ? listActions() : listNoteActions(noteId);
    void load.then((result) => {
      if (current) {
        setAnswer({ source: noteId ?? "session", attempt, revision, result });
      }
    });
    return () => {
      current = false;
    };
  }, [noteId, attempt, revision]);

  const shown =
    answer !== null &&
    answer.source === sourceKey &&
    answer.revision === revision &&
    (answer.attempt === attempt || request.keepShown);
  return {
    state: shown ? answer.result : { kind: "loading" },
    reread: () => {
      setRequest((last) => ({ attempt: last.attempt + 1, keepShown: false }));
    },
    refresh: () => {
      setRequest((last) => ({ attempt: last.attempt + 1, keepShown: true }));
    },
  };
}
