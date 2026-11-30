import { useEffect, useState } from "react";
import { listCustomerNotes, listVisitNotes } from "../../api/notes";

type NotesResult = Awaited<ReturnType<typeof listVisitNotes>>;
export type NotesState = { kind: "loading" } | NotesResult;

// What a note list hangs from: one visit, or one customer with its visit and customer-level notes.
export type NotesOwner = { kind: "visit"; visitId: string } | { kind: "customer"; customerId: string };

function idOf(owner: NotesOwner): string {
  return owner.kind === "visit" ? owner.visitId : owner.customerId;
}

// One read of the owner's notes per attempt, kept with the request it answers, so a late answer to
// an older read never shows. The notes live here only, never in a global store or the browser's
// storage, and go with the screen (ADR-0005).
export function useNotes(owner: NotesOwner): { state: NotesState; reread: () => void } {
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<{ key: string; result: NotesResult } | null>(null);
  const kind = owner.kind;
  const id = idOf(owner);
  const key = `${kind}|${id}|${String(attempt)}`;

  useEffect(() => {
    let current = true;
    const load = kind === "visit" ? listVisitNotes(id) : listCustomerNotes(id);
    void load.then((result) => {
      if (current) {
        setAnswer({ key: `${kind}|${id}|${String(attempt)}`, result });
      }
    });
    return () => {
      current = false;
    };
  }, [kind, id, attempt]);

  return {
    state: answer?.key === key ? answer.result : { kind: "loading" },
    reread: () => {
      setAttempt((count) => count + 1);
    },
  };
}
