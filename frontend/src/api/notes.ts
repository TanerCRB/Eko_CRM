import { isInstant } from "../time/warsaw";
import { apiRequest } from "./client";
import { isCustomerId } from "./customers";

// Shapes of backend/app/api/notes.py (NoteIn, NoteOut, NoteList), written by hand and checked
// against the OpenAPI document by the backend's contract check (EKO-1-35). Answers are read as
// unknown until each item passes `parseNote`; a list holding an item outside the contract, or a
// note of another visit or customer than the one asked for, is a failure, never a partial list.
// The text and the author's name go into no URL and no browser storage (ADR-0005-C13, C25).

// The whole body of a create and of an edit: the text only (an author, customer, visit, mark or
// time is a 422 unknown field on the server).
export interface NoteInput {
  text: string;
}

// `visit_id` is `null` for a customer-level note and is the only visit value a note carries
// (D-1 Q-F A). `created_at` is an RFC 3339 instant, shown only through `time/warsaw.ts`.
// `by_manager` is the stored manager mark, shown and never decided on; `authored_by_caller` is the
// server's answer to "may this caller edit it" (D-1 Q-E A); `author_name` is `null` when the
// author has no display name (G-8 A).
export interface Note {
  id: string;
  customer_id: string;
  visit_id: string | null;
  text: string;
  created_at: string;
  by_manager: boolean;
  author_name: string | null;
  authored_by_caller: boolean;
}

// Newest first, in the server's order (G-10 A); this client never reorders it.
export interface NoteList {
  items: Note[];
}

// Not exported, as the result unions in visits.ts: the contract check compares every exported type.
type ListResult = { kind: "listed"; notes: Note[] } | { kind: "notFound" } | { kind: "failed" };

// A refused write by its status: 403 (`not permitted`: a note the caller may read but did not
// write, or a visit the caller does not own), 404 (outside the caller's scope or nowhere) and 422
// (the text) stay apart; the 422 body is not read, since the text is its only field.
type WriteResult =
  | { kind: "saved"; note: Note }
  | { kind: "rejected" }
  | { kind: "notPermitted" }
  | { kind: "notFound" }
  | { kind: "failed" };

type Owner = { visitId: string } | { customerId: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isId(value: unknown): value is string {
  return typeof value === "string" && isCustomerId(value);
}

function parseNote(value: unknown): Note | null {
  if (!isRecord(value)) {
    return null;
  }
  const { id, customer_id, visit_id, text, created_at, by_manager, author_name } = value;
  const { authored_by_caller } = value;
  if (!isId(id) || !isId(customer_id) || !(visit_id === null || isId(visit_id))) {
    return null;
  }
  if (typeof text !== "string" || typeof created_at !== "string" || !isInstant(created_at)) {
    return null;
  }
  if (typeof by_manager !== "boolean" || typeof authored_by_caller !== "boolean") {
    return null;
  }
  if (author_name !== null && typeof author_name !== "string") {
    return null;
  }
  return { id, customer_id, visit_id, text, created_at, by_manager, author_name, authored_by_caller };
}

function belongsTo(note: Note, owner: Owner): boolean {
  return "visitId" in owner ? note.visit_id === owner.visitId : note.customer_id === owner.customerId;
}

function parseList(value: unknown, owner: Owner): Note[] | null {
  if (!isRecord(value) || !Array.isArray(value["items"])) {
    return null;
  }
  const notes: Note[] = [];
  for (const entry of value["items"]) {
    const parsed = parseNote(entry);
    if (parsed === null || !belongsTo(parsed, owner)) {
      return null;
    }
    notes.push(parsed);
  }
  return notes;
}

async function readList(path: `/api/${string}`, owner: Owner): Promise<ListResult> {
  const response = await apiRequest(path);
  if (response.kind === "ok") {
    const notes = parseList(response.body, owner);
    return notes === null ? { kind: "failed" } : { kind: "listed", notes };
  }
  if (response.kind === "failed" && response.status === 404) {
    return { kind: "notFound" };
  }
  return { kind: "failed" };
}

export function listVisitNotes(visitId: string): Promise<ListResult> {
  if (!isCustomerId(visitId)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return readList(`/api/visits/${visitId}/notes`, { visitId });
}

// The customer's visit notes and its customer-level notes together.
export function listCustomerNotes(customerId: string): Promise<ListResult> {
  if (!isCustomerId(customerId)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return readList(`/api/customers/${customerId}/notes`, { customerId });
}

// No idempotency key: the contract has none and a repeated create makes a second note (D-1, Out
// of scope); the form sends one request per submit.
async function write(
  path: `/api/${string}`,
  method: "POST" | "PUT",
  input: NoteInput,
): Promise<WriteResult> {
  const body: NoteInput = { text: input.text };
  const response = await apiRequest(path, { method, body });
  if (response.kind === "ok") {
    const note = parseNote(response.body);
    return note === null ? { kind: "failed" } : { kind: "saved", note };
  }
  if (response.kind !== "failed") {
    return { kind: "failed" };
  }
  switch (response.status) {
    case 422:
      return { kind: "rejected" };
    case 403:
      return { kind: "notPermitted" };
    case 404:
      return { kind: "notFound" };
    default:
      return { kind: "failed" };
  }
}

export function addVisitNote(visitId: string, input: NoteInput): Promise<WriteResult> {
  if (!isCustomerId(visitId)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return write(`/api/visits/${visitId}/notes`, "POST", input);
}

export function addCustomerNote(customerId: string, input: NoteInput): Promise<WriteResult> {
  if (!isCustomerId(customerId)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return write(`/api/customers/${customerId}/notes`, "POST", input);
}

// Only the author may change a note, and only its text (ADR-0003-C46); the server decides it.
export function editNote(noteId: string, input: NoteInput): Promise<WriteResult> {
  if (!isCustomerId(noteId)) {
    return Promise.resolve({ kind: "notFound" });
  }
  return write(`/api/notes/${noteId}`, "PUT", input);
}
