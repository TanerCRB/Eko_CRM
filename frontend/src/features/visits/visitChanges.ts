import { createContext, useContext, type RefCallback } from "react";
import type { VisitAction } from "./offers";

// How a listed visit's action buttons reach the RefusalScope that holds the open change dialog.
export interface VisitChanges {
  // Opens that change's dialog; `onChanged` reads the screen's visits again once it is answered.
  open: (visitId: string, action: VisitAction, onChanged: () => void) => void;
  // Marks the button that opens that change, wherever the visit is listed right now.
  opener: (visitId: string, action: VisitAction) => RefCallback<HTMLButtonElement>;
}

export const VisitChangesContext = createContext<VisitChanges | null>(null);

export function useVisitChanges(): VisitChanges {
  const changes = useContext(VisitChangesContext);
  if (changes === null) {
    throw new Error("visit actions are rendered outside a RefusalScope");
  }
  return changes;
}
