import { useEffect, useState } from "react";
import { listCustomerNotes, listVisitNotes } from "../../api/notes";

type NotesResult = Awaited<ReturnType<typeof listVisitNotes>>;
export type NotesState = { kind: "loading" } | NotesResult;

// What a note list hangs from: one visit, or one customer with its visit and customer-level notes.
export type NotesOwner = { kind: "visit"; visitId: string } | { kind: "customer"; customerId: string };

function idOf(owner: NotesOwner): string {
  return owner.kind === "visit" ? owner.visitId : owner.customerId;
}

interface Answer {
  owner: string;
  key: string;
  result: NotesResult;
}

// One read of the owner's notes per attempt and per `showing`; a late answer to an older read never
// shows. The last list stays while the same owner's notes are read again (`rereading`, EKO-4-13);
// any other last answer gives way to loading. The notes live here only, never in a global store or the browser's
// storage, and go with the screen (ADR-0005).
export function useNotes(
  owner: NotesOwner,
  showing = 0,
): { state: NotesState; rereading: boolean; reread: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const kind = owner.kind;
  const id = idOf(owner);
  const ownerKey = `${kind}|${id}`;
  const key = `${ownerKey}|${String(showing)}|${String(attempt)}`;

  useEffect(() => {
    let current = true;
    const load = kind === "visit" ? listVisitNotes(id) : listCustomerNotes(id);
    void load.then((result) => {
      if (current) {
        setAnswer({ owner: ownerKey, key, result });
      }
    });
    return () => {
      current = false;
    };
  }, [kind, id, ownerKey, key]);

  const settled = answer?.key === key;
  const kept = answer?.owner === ownerKey && answer.result.kind === "listed";
  return {
    state: answer !== null && (settled || kept) ? answer.result : { kind: "loading" },
    rereading: kept && !settled,
    reread: () => {
      setAttempt((count) => count + 1);
    },
  };
}
