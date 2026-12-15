import { createContext, useContext } from "react";
import type { Visit } from "../../api/visits";

export interface Decisions {
  // The one visit to prompt for now (gate 1 G-3 A): the earliest start not postponed in this page.
  next: Visit | null;
  // Hides the visit's prompt for the life of this page only (gate 1 Q-A5 A, ADR-0005-C12).
  postpone: (visitId: string) => void;
  // A decision the server accepted: the visit leaves the prompt and the read is asked again.
  decided: (visitId: string) => void;
  // Asks the prompt read again: the server refused a decision, so the visit may differ from it.
  reread: () => void;
}

// `null` where nothing is prompted: outside the signed-in app, or for a session without `rep`,
// which is never asked the prompt read (K-05).
export const DecisionsContext = createContext<Decisions | null>(null);

export function useDecisions(): Decisions | null {
  return useContext(DecisionsContext);
}
