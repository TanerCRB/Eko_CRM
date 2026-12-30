import { useEffect, useRef, useState } from "react";
import { startLink } from "../../api/calendarLink";
import { pageNavigation } from "../../api/navigation";
import { leaveBy } from "../../routing/location";
import { dropUnloadWarning } from "../../routing/unsaved";

type Failure = "refused" | "tryLater" | "unavailable";
export type LinkStartState = { kind: "idle" } | { kind: "starting" } | { kind: "failed"; reason: Failure };

// Starts a link or a relink: the provider's page is opened as a full page load, so nothing of
// this SPA's memory survives the round trip. One click sends one start; a refused start can be
// tried again.
export function useLinkStart() {
  const [state, setState] = useState<LinkStartState>({ kind: "idle" });
  const inFlight = useRef(false);

  // Back from the provider's page can restore this page from the back/forward cache with the
  // start still marked in flight; the start is offered again then (R-01).
  useEffect(() => {
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) {
        inFlight.current = false;
        setState({ kind: "idle" });
      }
    };
    window.addEventListener("pageshow", restored);
    return () => {
      window.removeEventListener("pageshow", restored);
    };
  }, []);

  const begin = () => {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setState({ kind: "starting" });
    void startLink().then((result) => {
      if (result.kind === "started") {
        dropUnloadWarning();
        pageNavigation.assign(result.url);
        return;
      }
      inFlight.current = false;
      setState({ kind: "failed", reason: result.kind });
    });
  };
  // The reconnect notice stands on every page, so typed text is asked about first (EKO-4-13).
  const start = () => {
    leaveBy(begin);
  };
  return { state, start };
}
