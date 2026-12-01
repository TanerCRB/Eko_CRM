import type { Visit } from "../../api/visits";

export type VisitAction = "move" | "remove" | "didNotHappen";

// What a visit offers by its server state: Planned is moved or deleted, Held can only be marked
// "did not happen", Cancelled offers nothing.
export function offeredActions(visit: Visit): readonly VisitAction[] {
  switch (visit.state) {
    case "planned":
      return ["move", "remove"];
    case "held":
      return ["didNotHappen"];
    case "cancelled":
      return [];
  }
}

export function offers(visit: Visit, action: VisitAction): boolean {
  return offeredActions(visit).includes(action);
}
