import { createContext, useContext } from "react";
import type { SessionInfo } from "../../api/auth";

// The signed-in session for the screens below the session gate; `null` outside it. It decides
// only what is shown: every request is decided by the server from the verified token.
export const SessionContext = createContext<SessionInfo | null>(null);

export function useSession(): SessionInfo | null {
  return useContext(SessionContext);
}

export function holdsManager(session: SessionInfo | null): boolean {
  return session?.roles.includes("manager") ?? false;
}

// Reads every rep's records and also plans as a rep (EKO-4-14, #276): a screen for the caller's own
// work asks the server for its own records only.
export function holdsRepAndManager(session: SessionInfo | null): boolean {
  return holdsRep(session) && holdsManager(session);
}

export function holdsRep(session: SessionInfo | null): boolean {
  return session?.roles.includes("rep") ?? false;
}
