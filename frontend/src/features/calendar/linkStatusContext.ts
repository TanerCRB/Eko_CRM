import { createContext, useContext } from "react";
import type { readLinkStatus } from "../../api/calendarLink";

type StatusResult = Awaited<ReturnType<typeof readLinkStatus>>;
export type LinkStatusState = { kind: "loading" } | StatusResult;

export interface LinkStatus {
  state: LinkStatusState;
  // True once `state` answers the read of the current location and change, false while the last
  // answer shown is an earlier page's (EKO-5-03: the page-open read waits for this arrival's).
  current: boolean;
  // Reads the status again: after a link, an unlink or a retry made in this SPA.
  changed: () => void;
}

// `null` where no status is read: outside the signed-in app, or for a session without `rep`,
// which may not hold a link (C-3 A) and is never asked about one.
export const LinkStatusContext = createContext<LinkStatus | null>(null);

export function useLinkStatus(): LinkStatus | null {
  return useContext(LinkStatusContext);
}

// The one state the reconnect notice is shown for (VIS-8); loading and a failed read show none.
export function accessLost(status: LinkStatus | null): boolean {
  return status?.state.kind === "read" && status.state.status === "access_lost";
}

// The one state the held notice is shown for (EKO-5-02, Q-A5 A).
export function linkHeld(status: LinkStatus | null): boolean {
  return status?.state.kind === "read" && status.state.status === "held";
}
