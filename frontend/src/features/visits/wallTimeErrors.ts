import type { planVisit } from "../../api/visits";
import { messages } from "../../i18n/pl";

// One mapping of a visit 422 to its fields, shared by the plan form and the change dialogs, so a
// DST reason reads the same wherever a wall time is typed (ADR-0002-C15).
export type Rejection = Extract<Awaited<ReturnType<typeof planVisit>>, { kind: "rejected" }>["fields"][number];

export type FieldName =
  | "customer"
  | "startDate"
  | "startTime"
  | "endDate"
  | "endTime"
  | "ownAddress";

// The two DST reasons are shown at the time of their side, each with its own text.
function placed(rejection: Rejection): { field: FieldName; text: string } | null {
  if (rejection.field === "customer") {
    return { field: "customer", text: messages.visit.customerInvalid };
  }
  if (rejection.field === "ownAddress") {
    return { field: "ownAddress", text: messages.visit.ownAddressInvalid };
  }
  if (rejection.field === "request") {
    return null;
  }
  const side = rejection.field;
  const date: FieldName = side === "start" ? "startDate" : "endDate";
  const time: FieldName = side === "start" ? "startTime" : "endTime";
  if ("part" in rejection) {
    return rejection.part === "date"
      ? { field: date, text: messages.visit.dateInvalid }
      : { field: time, text: messages.visit.timeInvalid };
  }
  switch (rejection.reason) {
    case "nonexistent":
      return { field: time, text: messages.visit.nonexistentTime };
    case "ambiguous":
      return { field: time, text: messages.visit.ambiguousTime };
    case "notAfterStart":
      return { field: time, text: messages.visit.endNotAfterStart };
    case "invalid":
      return { field: date, text: messages.visit.wallTimeInvalid };
  }
}

// The first message per field wins.
export function fieldErrors(rejections: readonly Rejection[]): Partial<Record<FieldName, string>> {
  const errors: Partial<Record<FieldName, string>> = {};
  for (const rejection of rejections) {
    const place = placed(rejection);
    if (place !== null && errors[place.field] === undefined) {
      errors[place.field] = place.text;
    }
  }
  return errors;
}
