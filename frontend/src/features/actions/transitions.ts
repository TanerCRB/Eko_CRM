import type { Action } from "../../api/actions";
import type { SessionInfo } from "../../api/auth";
import { holdsManager } from "../session/sessionContext";

type Status = Action["status"];

// The glossary's transitions (ACT-2), in the order the control offers them.
const GLOSSARY: Record<Status, readonly Status[]> = {
  to_do: ["in_progress", "done", "cancelled"],
  in_progress: ["done", "cancelled", "to_do"],
  done: ["to_do"],
  cancelled: ["to_do"],
};

const CLOSING: readonly Status[] = ["done", "cancelled"];

// What the status control offers, mirroring ADR-0003-C48: the owner (`owned_by_caller`, the
// server's answer) every glossary transition; a session holding `manager` on an action it does not
// own only Done or Cancelled, and only from To do or In progress; anyone else nothing. Display
// only: the server judges every change, and a refusal is shown as it answers.
export function offeredTransitions(action: Action, session: SessionInfo | null): readonly Status[] {
  const glossary = GLOSSARY[action.status];
  if (action.owned_by_caller) {
    return glossary;
  }
  if (holdsManager(session)) {
    return glossary.filter((status) => CLOSING.includes(status));
  }
  return [];
}
