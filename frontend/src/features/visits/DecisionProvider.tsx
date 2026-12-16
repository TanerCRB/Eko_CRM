import { useCallback, useEffect, useState, type ReactNode } from "react";
import { listAwaitingDecision, type Visit } from "../../api/visits";
import { useLocationPath } from "../../routing/location";
import { compareInstants } from "../../time/warsaw";
import { holdsRep, useSession } from "../session/sessionContext";
import { DecisionRevisionContext, DecisionsContext } from "./decisionContext";

type ReadResult = Awaited<ReturnType<typeof listAwaitingDecision>>;

// Only a visit the server reports Awaiting decision is prompted, earliest start first; a stable
// sort keeps the server's order on equal starts (gate 1 G-6 b A).
function promptable(result: ReadResult | null, postponed: ReadonlySet<string>): Visit[] {
  if (result?.kind !== "listed") {
    return [];
  }
  return result.visits
    .filter((visit) => visit.state === "awaiting_decision" && !postponed.has(visit.id))
    .sort((a, b) => compareInstants(a.starts_at, b.starts_at));
}

// The caller's own visits awaiting its decision (EKO-5-04, VIS-11), kept above the route switch so
// every page's shell can prompt. Read on sign-in and on every in-app navigation, so a visit that
// enters Awaiting decision is prompted on the next page at the latest, and after every answered
// decision; only for a session holding `rep`. Only the latest read's answer is kept. The answer and the postponements live in this component's memory only, never in browser
// storage, the URL or the server: a reload, a new tab or a new login starts without them, and the
// session gate gives every subject a fresh one (ADR-0005-C12, gate 1 Q-A5 A).
export function DecisionProvider({ children }: { children: ReactNode }) {
  const enabled = holdsRep(useSession());
  const path = useLocationPath();
  const [attempt, setAttempt] = useState(0);
  const [answer, setAnswer] = useState<ReadResult | null>(null);
  const [postponed, setPostponed] = useState<ReadonlySet<string>>(() => new Set());
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    if (!enabled) {
      return;
    }
    let current = true;
    void listAwaitingDecision().then((result) => {
      if (current) {
        setAnswer(result);
      }
    });
    return () => {
      current = false;
    };
  }, [enabled, path, attempt]);

  const next = promptable(answer, postponed)[0] ?? null;
  const postpone = useCallback((visitId: string) => {
    setPostponed((last) => new Set(last).add(visitId));
  }, []);
  const reread = useCallback(() => {
    setAttempt((last) => last + 1);
  }, []);
  // Not added to the postponements: a visit decided now may be deleted in Google again later. The
  // visit screens open under the prompt read their visits again (R-02).
  const decided = useCallback((visitId: string) => {
    setAnswer((last) =>
      last?.kind === "listed"
        ? { kind: "listed", visits: last.visits.filter((visit) => visit.id !== visitId) }
        : last,
    );
    setAttempt((last) => last + 1);
    setRevision((last) => last + 1);
  }, []);
  return (
    <DecisionsContext value={enabled ? { next, postpone, decided, reread } : null}>
      <DecisionRevisionContext value={revision}>{children}</DecisionRevisionContext>
    </DecisionsContext>
  );
}
