import type { Visit } from "../../api/visits";
import { messages } from "../../i18n/pl";

// The customer as a visit names it: a withheld customer (EKO-3-07 G-6 A) gets a fixed label, never
// an empty heading or "null" in an accessible name.
export function customerLabel(visit: Visit): string {
  return visit.customer.name ?? messages.visit.customerWithheld;
}
