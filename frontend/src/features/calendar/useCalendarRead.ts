import { useEffect, useEffectEvent, useRef } from "react";
import { readLinkStatus, requestCalendarRead } from "../../api/calendarLink";
import { compareInstants } from "../../time/warsaw";
import { useLinkStatus } from "./linkStatusContext";

// The worker looks for page-open requests every 2 s; 15 status reads give the read 30 s, the
// owner's own limit between two reads, before the screen stops waiting for it.
const STATUS_INTERVAL_MS = 2_000;
const STATUS_READS = 15;

function delay(ms: number): Promise<void> {
  return new Promise((done) => setTimeout(done, ms));
}

// `null` before: no completed read since linking, so any instant is a newer one.
function advanced(lastReadAt: string | null, before: string | null): boolean {
  return lastReadAt !== null && (before === null || compareInstants(lastReadAt, before) > 0);
}

// The page-open read of a screen that shows visits (EKO-5-03 K-06, gate-1 Q-1 A): once per mount,
// after the shell's link-status read for this arrival has answered `linked`, asks for an immediate
// read of the caller's own calendar; when the read started completes (`last_read_at` advances past
// the instant that answer held), `onRead` reads the screen's visits again. Nothing for a session
// without `rep` (no status provider) or without a working link (A-01). The 30 s limit is the
// backend's; an answer that started nothing, a refusal or a failure ends here and the page goes on.
export function useCalendarRead(onRead: () => void): void {
  const link = useLinkStatus();
  // The answer of an earlier page is not this arrival's: its link may have changed since.
  const state = link?.current === true ? link.state : undefined;
  const decided = useRef(false);
  const alive = useRef(false);
  const read = useEffectEvent(onRead);
  // A call, not a field read, so the check after each await is not narrowed away.
  const gone = () => !alive.current;

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    if (state === undefined || state.kind === "loading" || decided.current) {
      return;
    }
    decided.current = true;
    if (state.kind !== "read" || state.status !== "linked") {
      return;
    }
    const before = state.lastReadAt;
    void (async () => {
      const answer = await requestCalendarRead();
      if (gone() || answer.kind !== "answered" || !answer.started) {
        return;
      }
      for (let tries = 0; tries < STATUS_READS; tries += 1) {
        await delay(STATUS_INTERVAL_MS);
        if (gone()) {
          return;
        }
        const status = await readLinkStatus();
        if (gone() || (status.kind === "read" && status.status !== "linked")) {
          return;
        }
        if (status.kind === "read" && advanced(status.lastReadAt, before)) {
          read();
          return;
        }
      }
    })();
  }, [state]);
}
