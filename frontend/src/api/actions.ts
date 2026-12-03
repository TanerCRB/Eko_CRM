import { isCalendarDate, isInstant } from "../time/warsaw";
import { apiRequest } from "./client";
import { isCustomerId } from "./customers";

// Shapes of backend/app/api/actions.py (ActionCreate, ActionStatusIn, ActionOut, ActionList,
// ActionStatusChangeOut, ActionHistory, ActionReminders), written by hand and checked against the
// OpenAPI document by the backend's contract check (EKO-1-35). Answers are read as unknown until
// each item passes its parser; a list holding an item outside the contract is a failure, never a partial list.
// Overdue, the manager mark and the caller flags are the server's and are never recomputed here.
// The description and the names go into no URL and no browser storage (ADR-0005-C13, C26).

// The whole body of a create (ACT-1). `due_date` is a Europe/Warsaw calendar date `YYYY-MM-DD`,
// left out for none; an owner, author, status, mark, time or Overdue is a 422 unknown field.
export interface ActionInput {
  note_id: string;
  description: string;
  due_date?: string | null;
}

export interface ActionStatusInput {
  status: "to_do" | "in_progress" | "done" | "cancelled";
}

// `due_date` is a Europe/Warsaw calendar date or `null`, shown only through `time/warsaw.ts`;
// `overdue` is computed by the server when it answers (ACT-3); `by_manager` is the stored manager
// mark; `owned_by_caller` and `authored_by_caller` are the server's answer about this caller.
export interface Action {
  id: string;
  note_id: string;
  customer_id: string;
  description: string;
  due_date: string | null;
  status: "to_do" | "in_progress" | "done" | "cancelled";
  overdue: boolean;
  created_at: string;
  by_manager: boolean;
  owner_name: string | null;
  author_name: string | null;
  owned_by_caller: boolean;
  authored_by_caller: boolean;
}

// In the server's order, which is not part of the contract (D-1); this client never reorders it.
export interface ActionList {
  items: Action[];
}

// The caller's due actions (EKO-4-05, G-2 A): `count` is the server's and equals `items`; the
// entries are in the server's order (G-5 A) and are shown as given, never filtered here.
export interface ActionReminders {
  count: number;
  items: Action[];
}

export interface ActionStatusChange {
  from_status: "to_do" | "in_progress" | "done" | "cancelled";
  to_status: "to_do" | "in_progress" | "done" | "cancelled";
  changed_at: string;
  by_manager: boolean;
  changer_name: string | null;
  changed_by_caller: boolean;
}

// Oldest first, in the order the changes were recorded; empty for an action never moved (G-11 A).
export interface ActionHistory {
  items: ActionStatusChange[];
}

type Status = Action["status"];

// Not exported, as the result unions in notes.ts: the contract check compares every exported type.
type ListResult = { kind: "listed"; actions: Action[] } | { kind: "notFound" } | { kind: "failed" };

// A 422 names the field it refuses; only `loc` is read, never `msg` or `input` (the value).
type RejectedField = "description" | "dueDate" | "request";

type CreateResult =
  | { kind: "created"; action: Action }
  | { kind: "rejected"; fields: RejectedField[] }
  | { kind: "notPermitted" }
  | { kind: "notFound" }
  | { kind: "failed" };

// 403 `not permitted` (a change this caller may not make on an action it can read) is judged
// before 409 `transition not allowed` (the glossary refuses it from the stored status), C48.
type ChangeResult =
  | { kind: "changed"; action: Action }
  | { kind: "notPermitted" }
  | { kind: "notFound" }
  | { kind: "transitionRefused" }
  | { kind: "failed" };

type RemindersResult = { kind: "read"; count: number; actions: Action[] } | { kind: "failed" };

type HistoryResult =
  | { kind: "read"; changes: ActionStatusChange[] }
  | { kind: "notFound" }
  | { kind: "failed" };

const STATUSES: readonly Status[] = ["to_do", "in_progress", "done", "cancelled"];
const TRANSITION_REFUSED_DETAIL = "transition not allowed";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isId(value: unknown): value is string {
  return typeof value === "string" && isCustomerId(value);
}

function isStatus(value: unknown): value is Status {
  return STATUSES.some((status) => status === value);
}

function isName(value: unknown): value is string | null {
  return value === null || typeof value === "string";
}

function isInstantText(value: unknown): value is string {
  return typeof value === "string" && isInstant(value);
}

function isDueDate(value: unknown): value is string | null {
  return value === null || (typeof value === "string" && isCalendarDate(value));
}

function parseAction(value: unknown): Action | null {
  if (!isRecord(value)) {
    return null;
  }
  const { id, note_id, customer_id, description, due_date, status, overdue, created_at } = value;
  const { by_manager, owner_name, author_name, owned_by_caller, authored_by_caller } = value;
  if (!isId(id) || !isId(note_id) || !isId(customer_id) || typeof description !== "string") {
    return null;
  }
  if (!isDueDate(due_date) || !isStatus(status) || !isInstantText(created_at)) {
    return null;
  }
  if (!isName(owner_name) || !isName(author_name)) {
    return null;
  }
  if (
    typeof overdue !== "boolean" ||
    typeof by_manager !== "boolean" ||
    typeof owned_by_caller !== "boolean" ||
    typeof authored_by_caller !== "boolean"
  ) {
    return null;
  }
  return {
    id,
    note_id,
    customer_id,
    description,
    due_date,
    status,
    overdue,
    created_at,
    by_manager,
    owner_name,
    author_name,
    owned_by_caller,
    authored_by_caller,
  };
}

function parseChange(value: unknown): ActionStatusChange | null {
  if (!isRecord(value)) {
    return null;
  }
  const { from_status, to_status, changed_at, by_manager, changer_name, changed_by_caller } = value;
  if (!isStatus(from_status) || !isStatus(to_status) || !isInstantText(changed_at)) {
    return null;
  }
  if (typeof by_manager !== "boolean" || typeof changed_by_caller !== "boolean") {
    return null;
  }
  if (!isName(changer_name)) {
    return null;
  }
  return { from_status, to_status, changed_at, by_manager, changer_name, changed_by_caller };
}

function parseItems<T>(body: unknown, parse: (value: unknown) => T | null): T[] | null {
  if (!isRecord(body) || !Array.isArray(body["items"])) {
    return null;
  }
  const parsed: T[] = [];
  for (const entry of body["items"]) {
    const item = parse(entry);
    if (item === null) {
      return null;
    }
    parsed.push(item);
  }
  return parsed;
}

async function readList(
  path: `/api/${string}`,
  belongs: (action: Action) => boolean,
): Promise<ListResult> {
  const response = await apiRequest(path);
  if (response.kind === "ok") {
    const actions = parseItems(response.body, parseAction);
    return actions === null || !actions.every(belongs)
      ? { kind: "failed" }
      : { kind: "listed", actions };
  }
  if (response.kind === "failed" && response.status === 404) {
    return { kind: "notFound" };
  }
  return { kind: "failed" };
}

// Every action the session may read: a rep's own customers', the manager's all (G-12 A).
export function listActions(): Promise<ListResult> {
  return readList("/api/actions", () => true);
}

export function listNoteActions(noteId: string): Promise<ListResult> {
  if (!isCustomerId(noteId)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return readList(`/api/notes/${noteId}/actions`, (action) => action.note_id === noteId);
}

// Every refusal (401, 403, 503, any other) and every answer outside the contract is one failure:
// the screen never turns it into "nothing due" or a count of its own (K-06).
export async function readReminders(): Promise<RemindersResult> {
  const response = await apiRequest("/api/reminders");
  if (response.kind !== "ok" || !isRecord(response.body)) {
    return { kind: "failed" };
  }
  const { count } = response.body;
  const actions = parseItems(response.body, parseAction);
  if (actions === null || typeof count !== "number" || count !== actions.length) {
    return { kind: "failed" };
  }
  return { kind: "read", count, actions };
}

function rejectedField(entry: unknown): RejectedField {
  const loc = isRecord(entry) ? entry["loc"] : undefined;
  if (!Array.isArray(loc) || loc.length !== 2 || loc[0] !== "body") {
    return "request";
  }
  if (loc[1] === "description") {
    return "description";
  }
  return loc[1] === "due_date" ? "dueDate" : "request";
}

function parseRejection(body: unknown): RejectedField[] {
  if (!isRecord(body) || !Array.isArray(body["detail"]) || body["detail"].length === 0) {
    return ["request"];
  }
  return body["detail"].map(rejectedField);
}

// No idempotency key: the contract has none and a repeated create makes a second action (Out of
// scope); the form sends one request per submit.
export async function createAction(input: ActionInput): Promise<CreateResult> {
  const body: ActionInput = { note_id: input.note_id, description: input.description };
  if (input.due_date !== undefined) {
    body.due_date = input.due_date;
  }
  const response = await apiRequest("/api/actions", { method: "POST", body });
  if (response.kind === "ok") {
    const action = parseAction(response.body);
    return action === null ? { kind: "failed" } : { kind: "created", action };
  }
  if (response.kind !== "failed") {
    return { kind: "failed" };
  }
  switch (response.status) {
    case 422:
      return { kind: "rejected", fields: parseRejection(response.body) };
    case 403:
      return { kind: "notPermitted" };
    case 404:
      return { kind: "notFound" };
    default:
      return { kind: "failed" };
  }
}

// Whether the change is allowed is the server's to decide (ACT-2, ADR-0003-C48), never this
// client's; the screen only offers what the server would accept.
export async function changeActionStatus(actionId: string, status: Status): Promise<ChangeResult> {
  if (!isCustomerId(actionId)) {
    return { kind: "notFound" };
  }
  const body: ActionStatusInput = { status };
  const response = await apiRequest(`/api/actions/${actionId}/status`, { method: "POST", body });
  if (response.kind === "ok") {
    const action = parseAction(response.body);
    return action === null ? { kind: "failed" } : { kind: "changed", action };
  }
  if (response.kind !== "failed") {
    return { kind: "failed" };
  }
  switch (response.status) {
    case 403:
      return { kind: "notPermitted" };
    case 404:
      return { kind: "notFound" };
    case 409:
      return isRecord(response.body) && response.body["detail"] === TRANSITION_REFUSED_DETAIL
        ? { kind: "transitionRefused" }
        : { kind: "failed" };
    default:
      return { kind: "failed" };
  }
}

export async function readActionHistory(actionId: string): Promise<HistoryResult> {
  if (!isCustomerId(actionId)) {
    return { kind: "notFound" };
  }
  const response = await apiRequest(`/api/actions/${actionId}/history`);
  if (response.kind === "ok") {
    const changes = parseItems(response.body, parseChange);
    return changes === null ? { kind: "failed" } : { kind: "read", changes };
  }
  if (response.kind === "failed" && response.status === 404) {
    return { kind: "notFound" };
  }
  return { kind: "failed" };
}
