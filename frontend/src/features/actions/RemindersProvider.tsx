import { useEffect, useState, type ReactNode } from "react";
import { readReminders } from "../../api/actions";
import { useWarsawToday } from "../../time/useWarsawToday";
import { holdsManager, holdsRep, useSession } from "../session/sessionContext";
import { RemindersContext, type RemindersState } from "./remindersContext";

// The caller's due actions, kept above the route switch so moving between screens never reads
// them again. They are read on sign-in, when the Europe/Warsaw day changes and after a write the
// server accepted in this SPA, or when the user retries a failed read (EKO-4-14), and at no other
// time: no polling, and the day hook's recheck sets the same day, which reads nothing (K-07). Only the latest read's answer is shown (attempt guard,
// as useActions); the last answer stays shown meanwhile. Nothing is stored: the answer lives in
// this component's memory only, and the session gate gives every subject a fresh one (ADR-0005).
export function RemindersProvider({ children }: { children: ReactNode }) {
  const session = useSession();
  const enabled = holdsRep(session) || holdsManager(session);
  const day = useWarsawToday();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<RemindersState>({ kind: "loading" });

  useEffect(() => {
    if (!enabled) {
      return;
    }
    let current = true;
    void readReminders().then((result) => {
      if (current) {
        setState(result);
      }
    });
    return () => {
      current = false;
    };
  }, [enabled, day, attempt]);

  const written = () => {
    setAttempt((last) => last + 1);
  };
  const retry = () => {
    setState({ kind: "loading" });
    setAttempt((last) => last + 1);
  };
  return (
    <RemindersContext value={enabled ? { state, written, retry } : null}>
      {children}
    </RemindersContext>
  );
}
