import { createContext, useContext } from "react";
import type { readReminders } from "../../api/actions";

type RemindersResult = Awaited<ReturnType<typeof readReminders>>;
export type RemindersState = { kind: "loading" } | RemindersResult;

export interface Reminders {
  state: RemindersState;
  // Called once the server accepted a status change or a create made in this SPA (K-07).
  written: () => void;
  // The user's own retry after a failed read (EKO-4-14, decision D11 on #322).
  retry: () => void;
}

// `null` where no reminders are read: outside the signed-in app, or for a session holding
// neither `rep` nor `manager` (the server refuses those, ADR-0003-C50).
export const RemindersContext = createContext<Reminders | null>(null);

export function useReminders(): Reminders | null {
  return useContext(RemindersContext);
}

const nothing = () => undefined;

// What a screen calls after the server accepted its status change or create; nothing where no
// reminders are read.
export function useRemindersWritten(): () => void {
  return useContext(RemindersContext)?.written ?? nothing;
}
