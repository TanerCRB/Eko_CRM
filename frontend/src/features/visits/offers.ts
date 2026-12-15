import type { Visit } from "../../api/visits";

export type VisitAction = "move" | "remove" | "didNotHappen";

// What a visit offers by its server state: Planned is moved or deleted, Held can only be marked
// "did not happen", Cancelled offers nothing. Awaiting decision offers nothing until EKO-5-04
// builds its prompt (EKO-5-03 K-05, gate-1 G-1 A).
export function offeredActions(visit: Visit): readonly VisitAction[] {
  switch (visit.state) {
    case "planned":
      return ["move", "remove"];
    case "held":
      return ["didNotHappen"];
    case "cancelled":
    case "awaiting_decision":
      return [];
  }
}

export function offers(visit: Visit, action: VisitAction): boolean {
  return offeredActions(visit).includes(action);
}
