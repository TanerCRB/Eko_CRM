import { createContext, useContext, type RefCallback } from "react";
import type { VisitAction } from "./offers";

// How a listed visit's action buttons reach the RefusalScope that holds the open change dialog.
// What a listed visit offers that can hold focus: its changes and the link to its own view.
export type VisitControl = VisitAction | "open";

export interface VisitChanges {
  // Opens that change's dialog; `onChanged` reads the screen's visits again once it is answered.
  open: (visitId: string, action: VisitAction, onChanged: () => void) => void;
  // Marks that control, wherever the visit is listed right now, so focus can follow the visit.
  opener: (visitId: string, control: VisitControl) => RefCallback<HTMLElement>;
}

export const VisitChangesContext = createContext<VisitChanges | null>(null);

export function useVisitChanges(): VisitChanges {
  const changes = useContext(VisitChangesContext);
  if (changes === null) {
    throw new Error("visit actions are rendered outside a RefusalScope");
  }
  return changes;
}
