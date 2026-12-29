import { useEffect, useState } from "react";
import { listVisitPeriod, listVisits } from "../../api/visits";
import { compareInstants } from "../../time/warsaw";

type VisitsResult = Awaited<ReturnType<typeof listVisits>>;
export type VisitsState = { kind: "loading" } | VisitsResult;

// Both inclusive Europe/Warsaw dates; `null` instead reads every visit the caller may read.
export interface VisitsRequest {
  first: string;
  last: string;
  // Only the caller's own visits, of those it may read.
  own?: boolean;
}

function requestOf(first: string | null, last: string | null, own: boolean): string {
  return `${first ?? "all"}|${last ?? "all"}|${own ? "own" : "visible"}`;
}

function inStartOrder(result: VisitsResult): VisitsResult {
  if (result.kind !== "listed") {
    return result;
  }
  // A stable sort: visits with the same start keep the server's order.
  const visits = [...result.visits].sort((a, b) => compareInstants(a.starts_at, b.starts_at));
  return { kind: "listed", visits };
}

// One read of the server's visits per request and attempt. An answer is kept with the request and
// attempt it answers, so a late answer to an older one never shows and a new request shows loading
// until its own answer arrives. A retry of the same request keeps showing that request's last
// listed answer until the new one arrives, so the rows and an open change dialog stay mounted
// through the re-read after a change (EKO-4-08). `refresh`, raised by the screen above, is read
// again the same way (EKO-5-03: a completed page-open read). The server state lives here only,
// never copied into a global store. `follow` is a retry nobody asked for (EKO-4-14: a shown visit
// ended): when it fails, the last listed answer stays, as a new list, unless a read the user's own
// change needed was still unanswered.
export function useVisits(
  request: VisitsRequest | null,
  refresh = 0,
): { state: VisitsState; retry: () => void; follow: () => void } {
  const [{ retries, quiet }, setRequested] = useState({ retries: 0, quiet: false });
  const attempt = retries + refresh;
  const [answer, setAnswer] = useState<{
    request: string;
    attempt: number;
    result: VisitsResult;
  } | null>(null);
  const first = request?.first ?? null;
  const last = request?.last ?? null;
  const own = request?.own ?? false;

  useEffect(() => {
    let current = true;
    const load =
      first === null || last === null ? listVisits() : listVisitPeriod({ first, last, own });
    void load.then((result) => {
      if (!current) {
        return;
      }
      const asked = requestOf(first, last, own);
      setAnswer((shownNow) =>
        quiet &&
        result.kind === "failed" &&
        shownNow?.result.kind === "listed" &&
        shownNow.request === asked &&
        shownNow.attempt === attempt - 1
          ? { ...shownNow, attempt, result: { kind: "listed", visits: [...shownNow.result.visits] } }
          : { request: asked, attempt, result: inStartOrder(result) },
      );
    });
    return () => {
      current = false;
    };
  }, [first, last, own, attempt, quiet]);

  const sameRequest = answer?.request === requestOf(first, last, own);
  const shown =
    sameRequest && (answer.attempt === attempt || answer.result.kind === "listed")
      ? answer.result
      : null;
  return {
    state: shown ?? { kind: "loading" },
    retry: () => {
      setRequested((last) => ({ retries: last.retries + 1, quiet: false }));
    },
    follow: () => {
      setRequested((last) => ({ retries: last.retries + 1, quiet: true }));
    },
  };
}
