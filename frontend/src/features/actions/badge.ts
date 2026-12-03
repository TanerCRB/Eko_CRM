import type { Action } from "../../api/actions";
import type { ActionStatus } from "../../components/StatusBadge";

// The badge's P2 names for the API's status values; the API vocabulary stops at the feature layer.
export const BADGE: Record<Action["status"], ActionStatus> = {
  to_do: "todo",
  in_progress: "progress",
  done: "done",
  cancelled: "cancelled",
};
