import { useCallback, useEffect, useState, type ReactNode } from "react";
import { readLinkStatus } from "../../api/calendarLink";
import { useLocationPath } from "../../routing/location";
import { holdsRep, useSession } from "../session/sessionContext";
import { LinkStatusContext, type LinkStatusState } from "./linkStatusContext";

// The caller's own link status, kept above the route switch so every page's shell can show the
// reconnect notice (K-04). It is read on sign-in, on every in-app navigation and after a link
// change made in this SPA; the read calls no provider (K-04), so no page waits on Google. Only
// the latest read's answer is shown, and the last one stays shown meanwhile. Nothing is stored:
// the answer lives in memory only, and the session gate gives every subject a fresh one.
export function LinkStatusProvider({ children }: { children: ReactNode }) {
  const enabled = holdsRep(useSession());
  const path = useLocationPath();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<LinkStatusState>({ kind: "loading" });

  useEffect(() => {
    if (!enabled) {
      return;
    }
    let current = true;
    void readLinkStatus().then((result) => {
      if (current) {
        setState(result);
      }
    });
    return () => {
      current = false;
    };
  }, [enabled, path, attempt]);

  const changed = useCallback(() => {
    setAttempt((last) => last + 1);
  }, []);
  return (
    <LinkStatusContext value={enabled ? { state, changed } : null}>{children}</LinkStatusContext>
  );
}
