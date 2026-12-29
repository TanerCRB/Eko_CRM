import { isCalendarDate, isInstant } from "../time/warsaw";
import { apiRequest } from "./client";
import { isCustomerId } from "./customers";

// Shapes of backend/app/api/visits.py (WallTimeIn, VisitCreate, VisitChange, VisitTimes,
// VisitCustomerOut, VisitOut, VisitList, the period query), written by hand and checked against the OpenAPI document by the
// backend's contract check (EKO-1-35). A wall time crosses exactly as typed, a Europe/Warsaw date
// `YYYY-MM-DD` and a time `HH:MM` with no offset (ADR-0001 Constraint 3): this client never turns
// it into an instant. Answers are read as unknown until each item passes `parseVisit`. The 422 is
// FastAPI's shared HTTPValidationError, mirrored once as `ValidationProblem` in customers.ts; only
// its `type` and `loc` are read here, never `msg`.

export interface WallTimeInput {
  date: string;
  time: string;
}

// `own_address` is left out when not given; `null` mirrors the document.
export interface VisitInput {
  customer_id: string;
  start: WallTimeInput;
  end: WallTimeInput;
  own_address?: string | null;
}

// The edit states the whole visit (EKO-4-02 A-5 A): an own address left out, `null` or blank is
// none (Q-3 A), so an edit that keeps it sends it again.
export interface VisitChangeInput {
  start: WallTimeInput;
  end: WallTimeInput;
  own_address?: string | null;
}

// The delete prompt's reschedule: the new times only; the stored own address stays (A-6).
export interface VisitTimesInput {
  start: WallTimeInput;
  end: WallTimeInput;
}

// The customer's current address (G-8 A), shown when the visit has no own address. `name` and the
// address parts are null when the caller's scope lacks the customer (EKO-3-07 G-6 A); `id` is always set.
export interface VisitCustomer {
  id: string;
  name: string | null;
  street: string | null;
  postal_code: string | null;
  town: string | null;
  voivodeship: string | null;
  county: string | null;
}

// `starts_at`/`ends_at` are RFC 3339 instants, shown only through `time/warsaw.ts`; `state` is the
// server's, `cancelled` and `awaiting_decision` (EKO-5-03: the event was deleted in the owner's
// calendar) stored facts and the others derived from its clock, never recomputed here. `moved`: the start was changed at least once (glossary "Moved"). `unsynchronised`: the
// visit's latest change has not been confirmed by the owner's calendar (glossary "Unsynchronised").
export interface Visit {
  id: string;
  customer: VisitCustomer;
  starts_at: string;
  ends_at: string;
  own_address: string | null;
  state: "planned" | "held" | "cancelled" | "awaiting_decision";
  moved: boolean;
  unsynchronised: boolean;
}

export interface VisitList {
  items: Visit[];
}

// Both inclusive Europe/Warsaw dates; a day is `first` = `last`. `own`: only the visits the caller
// owns, of those it may read.
export interface VisitPeriodQuery {
  first: string;
  last: string;
  own?: boolean;
}

// Not exported, as `EditResult` in customers.ts: the contract check compares every exported type.
type VisitsResult = { kind: "listed"; visits: Visit[] } | { kind: "failed" };

type ReadResult = { kind: "found"; visit: Visit } | { kind: "notFound" } | { kind: "failed" };

type WallTimeSide = "start" | "end";

// Which field a 422 names. The two DST reasons of ADR-0002-C15 stay apart.
type PlanRejection =
  | { field: "customer" }
  | { field: WallTimeSide; reason: "nonexistent" | "ambiguous" | "invalid" }
  | { field: WallTimeSide; part: "date" | "time" }
  | { field: "end"; reason: "notAfterStart" }
  | { field: "ownAddress" }
  | { field: "request" };

// What an edit, a reschedule, a cancel or a decision answered; `refused` is any 403, told apart by
// the screen. `notAwaitingDecision` comes from a decision only (EKO-5-04 Q-A6 A).
type ChangeResult =
  | { kind: "changed"; visit: Visit }
  | { kind: "rejected"; fields: PlanRejection[] }
  | { kind: "notFound" }
  | { kind: "held" }
  | { kind: "cancelled" }
  | { kind: "restoreFirst" }
  | { kind: "notAwaitingDecision" }
  | { kind: "refused" }
  | { kind: "failed" };

type PlanResult =
  | { kind: "planned"; visit: Visit }
  | { kind: "rejected"; fields: PlanRejection[] }
  | { kind: "notFound" }
  | { kind: "restoreFirst" }
  | { kind: "refused" }
  | { kind: "failed" };

// The machine values the backend pins for the two refusals (backend/app/api/visits.py).
const NONEXISTENT_TYPE = "nonexistent_local_time";
const AMBIGUOUS_TYPE = "ambiguous_local_time";
const RESTORE_FIRST_DETAIL = "restore it first";
const HELD_DETAIL = "visit held";
const CANCELLED_DETAIL = "visit cancelled";
const NOT_AWAITING_DECISION_DETAIL = "not awaiting decision";
const STATES: readonly Visit["state"][] = ["planned", "held", "cancelled", "awaiting_decision"];
const ADDRESS_PARTS = ["street", "postal_code", "town", "voivodeship", "county"] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isText(value: unknown): value is string {
  return typeof value === "string";
}

function isOptionalText(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function isState(value: unknown): value is Visit["state"] {
  return STATES.some((state) => state === value);
}

function parseCustomer(value: unknown): VisitCustomer | null {
  if (!isRecord(value)) {
    return null;
  }
  const { id, name } = value;
  if (!isText(id) || !isCustomerId(id) || !isOptionalText(name)) {
    return null;
  }
  const parts = ADDRESS_PARTS.map((part) => value[part]);
  if (!parts.every(isOptionalText)) {
    return null;
  }
  const [street, postal_code, town, voivodeship, county] = parts;
  return {
    id,
    name,
    street: street ?? null,
    postal_code: postal_code ?? null,
    town: town ?? null,
    voivodeship: voivodeship ?? null,
    county: county ?? null,
  };
}

function parseVisit(value: unknown): Visit | null {
  if (!isRecord(value)) {
    return null;
  }
  const { id, starts_at, ends_at, own_address, state, moved, unsynchronised } = value;
  const customer = parseCustomer(value["customer"]);
  if (!isText(id) || !isCustomerId(id) || customer === null) {
    return null;
  }
  if (!isText(starts_at) || !isInstant(starts_at) || !isText(ends_at) || !isInstant(ends_at)) {
    return null;
  }
  if (!isOptionalText(own_address) || !isState(state)) {
    return null;
  }
  // Absent only from a backend before EKO-4-02, which moves nothing (A-F02); any other value that
  // is not a boolean is outside the contract.
  if (moved !== undefined && typeof moved !== "boolean") {
    return null;
  }
  // Absent only from a backend before EKO-5-02, which flags nothing; the server reads a visit
  // without a sync record the same way (A-02).
  if (unsynchronised !== undefined && typeof unsynchronised !== "boolean") {
    return null;
  }
  return {
    id,
    customer,
    starts_at,
    ends_at,
    own_address,
    state,
    moved: moved ?? false,
    unsynchronised: unsynchronised ?? false,
  };
}

function parseVisitList(value: unknown): Visit[] | null {
  if (!isRecord(value) || !Array.isArray(value["items"])) {
    return null;
  }
  const visits: Visit[] = [];
  for (const entry of value["items"]) {
    const parsed = parseVisit(entry);
    if (parsed === null) {
      return null;
    }
    visits.push(parsed);
  }
  return visits;
}

async function readList(path: `/api/${string}`): Promise<VisitsResult> {
  const response = await apiRequest(path);
  if (response.kind !== "ok") {
    return { kind: "failed" };
  }
  const visits = parseVisitList(response.body);
  return visits === null ? { kind: "failed" } : { kind: "listed", visits };
}

// One visit the caller may read, for its own view (EKO-4-03); one outside the caller's scope is
// answered as one that exists nowhere.
export async function readVisit(id: string): Promise<ReadResult> {
  if (!isCustomerId(id)) {
    return { kind: "notFound" };
  }
  const response = await apiRequest(`/api/visits/${id}`);
  if (response.kind === "ok") {
    const visit = parseVisit(response.body);
    return visit === null ? { kind: "failed" } : { kind: "found", visit };
  }
  if (response.kind === "failed" && response.status === 404) {
    return { kind: "notFound" };
  }
  return { kind: "failed" };
}

// Every visit the caller may read, past and future.
export function listVisits(): Promise<VisitsResult> {
  return readList("/api/visits");
}

// The dates go into the request's query only, never into the SPA's location (ADR-0005-C13).
export function listVisitPeriod(query: VisitPeriodQuery): Promise<VisitsResult> {
  if (!isCalendarDate(query.first) || !isCalendarDate(query.last)) {
    return Promise.resolve({ kind: "failed" });
  }
  const params = new URLSearchParams({ first: query.first, last: query.last });
  if (query.own === true) {
    params.set("own", "true");
  }
  return readList(`/api/visits/period?${params.toString()}`);
}

function rejectedField(entry: unknown): PlanRejection {
  if (!isRecord(entry) || !Array.isArray(entry["loc"]) || entry["loc"][0] !== "body") {
    return { field: "request" };
  }
  const type = entry["type"];
  const loc: unknown[] = entry["loc"];
  const [, top, part] = loc;
  if (top === "customer_id" && loc.length === 2) {
    return { field: "customer" };
  }
  if (top === "own_address" && loc.length === 2) {
    return { field: "ownAddress" };
  }
  if (top !== "start" && top !== "end") {
    return { field: "request" };
  }
  if (loc.length === 3 && (part === "date" || part === "time")) {
    return { field: top, part };
  }
  if (loc.length !== 2) {
    return { field: "request" };
  }
  if (type === NONEXISTENT_TYPE) {
    return { field: top, reason: "nonexistent" };
  }
  if (type === AMBIGUOUS_TYPE) {
    return { field: top, reason: "ambiguous" };
  }
  if (top === "end" && type === "value_error") {
    return { field: "end", reason: "notAfterStart" };
  }
  return { field: top, reason: "invalid" };
}

function parseRejection(body: unknown): PlanRejection[] {
  if (!isRecord(body) || !Array.isArray(body["detail"]) || body["detail"].length === 0) {
    return [{ field: "request" }];
  }
  return body["detail"].map(rejectedField);
}

// No idempotency key: the contract has none, and a repeat after a timeout makes a second visit
// (Out of scope); the form sends one create per submit.
export async function planVisit(input: VisitInput): Promise<PlanResult> {
  const response = await apiRequest("/api/visits", { method: "POST", body: input });
  if (response.kind === "ok") {
    const visit = parseVisit(response.body);
    return visit === null ? { kind: "failed" } : { kind: "planned", visit };
  }
  if (response.kind !== "failed") {
    return { kind: "failed" };
  }
  if (response.status === 422) {
    return { kind: "rejected", fields: parseRejection(response.body) };
  }
  if (response.status === 404) {
    return { kind: "notFound" };
  }
  if (response.status === 403) {
    return { kind: "refused" };
  }
  if (response.status === 409 && isRecord(response.body)) {
    return response.body["detail"] === RESTORE_FIRST_DETAIL
      ? { kind: "restoreFirst" }
      : { kind: "failed" };
  }
  return { kind: "failed" };
}

// The four 409 texts of a change or a decision, compared byte for byte; any other is a failure.
function conflict(body: unknown): ChangeResult {
  const detail = isRecord(body) ? body["detail"] : undefined;
  if (detail === NOT_AWAITING_DECISION_DETAIL) {
    return { kind: "notAwaitingDecision" };
  }
  if (detail === HELD_DETAIL) {
    return { kind: "held" };
  }
  if (detail === CANCELLED_DETAIL) {
    return { kind: "cancelled" };
  }
  return detail === RESTORE_FIRST_DETAIL ? { kind: "restoreFirst" } : { kind: "failed" };
}

async function change(
  path: `/api/${string}`,
  method: "POST" | "PUT",
  body?: VisitChangeInput | VisitTimesInput,
): Promise<ChangeResult> {
  const response = await apiRequest(path, body === undefined ? { method } : { method, body });
  if (response.kind === "ok") {
    const visit = parseVisit(response.body);
    return visit === null ? { kind: "failed" } : { kind: "changed", visit };
  }
  if (response.kind !== "failed") {
    return { kind: "failed" };
  }
  switch (response.status) {
    case 422:
      return { kind: "rejected", fields: parseRejection(response.body) };
    case 404:
      return { kind: "notFound" };
    case 403:
      return { kind: "refused" };
    case 409:
      return conflict(response.body);
    default:
      return { kind: "failed" };
  }
}

// A move or an edit; whether it sets Moved is the server's to decide (VIS-9), never this client's.
export function editVisit(id: string, input: VisitChangeInput): Promise<ChangeResult> {
  if (!isCustomerId(id)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return change(`/api/visits/${id}`, "PUT", input);
}

export function rescheduleVisit(id: string, input: VisitTimesInput): Promise<ChangeResult> {
  if (!isCustomerId(id)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return change(`/api/visits/${id}/reschedule`, "POST", input);
}

// Cancelled (VIS-10), also "did not happen" on a Held visit (VIS-13); a repeat answers the visit
// unchanged (A-7 A), so a retry after a lost answer changes nothing.
export function cancelVisit(id: string): Promise<ChangeResult> {
  if (!isCustomerId(id)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return change(`/api/visits/${id}/cancel`, "POST");
}

// EKO-5-04 (ADR-0003-C57): the caller's own Awaiting-decision visits its decision could write,
// in start order; asked only by a session holding `rep`, which the server requires.
export function listAwaitingDecision(): Promise<VisitsResult> {
  return readList("/api/visits/awaiting-decision");
}

// The owner's decision on an Awaiting-decision visit (EKO-5-04, Q-A1 A): the new times exactly as
// the VIS-10 reschedule's body. Whether it sets Moved and leaves Awaiting decision is the server's.
export function decideReschedule(id: string, input: VisitTimesInput): Promise<ChangeResult> {
  if (!isCustomerId(id)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return change(`/api/visits/${id}/decision/reschedule`, "POST", input);
}

// Cancel for good, with no body; a repeat is refused `not awaiting decision` and changes nothing.
export function decideCancel(id: string): Promise<ChangeResult> {
  if (!isCustomerId(id)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return change(`/api/visits/${id}/decision/cancel`, "POST");
}
