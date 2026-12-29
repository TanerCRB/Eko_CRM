import { useEffect, useEffectEvent } from "react";
import type { Visit } from "../../api/visits";
import { msUntil } from "../../time/warsaw";

// A server whose clock is behind the device's may still answer Planned at the end, and the read may
// fail: asked again after this long. Also the longest single wait, so a sleep or a clock change is noticed.
const RECHECK_MS = 60_000;

// Calls `onEnd` once the earliest end among the shown Planned visits has passed, so the screen
// reads the server's state again (EKO-4-14, #275); the state itself is never derived here. Nothing
// is asked before that end, nor while no Planned visit is shown.
export function useVisitEnd(visits: readonly Visit[], onEnd: () => void): void {
  const ended = useEffectEvent(onEnd);
  useEffect(() => {
    const planned = visits.filter((visit) => visit.state === "planned");
    if (planned.length === 0) {
      return;
    }
    const untilEnd = () => Math.min(...planned.map((visit) => msUntil(visit.ends_at)));
    let timer: ReturnType<typeof setTimeout> | undefined;
    const arm = (delay: number) => {
      timer = setTimeout(
        () => {
          const left = untilEnd();
          if (left > 0) {
            arm(left);
            return;
          }
          ended();
        },
        Math.min(delay, RECHECK_MS),
      );
    };
    const left = untilEnd();
    arm(left > 0 ? left : RECHECK_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [visits]);
}
