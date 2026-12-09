import { vi } from "vitest";
import type { Action, ActionHistory, ActionList, ActionStatusChange } from "../../src/api/actions";
import type { Problem } from "../../src/api/auth";
import type { CustomerRecord, ValidationProblem } from "../../src/api/customers";
import type { Note, NoteList } from "../../src/api/notes";
import type { Visit } from "../../src/api/visits";

// Bodies are typed by the contracts layer, so a contract change breaks the stubs at compile time.
export type ActionReply =
  | { status: 200; body: ActionList }
  | { status: 200 | 201; body: Action }
  | { status: 200; body: ActionHistory }
  | { status: 200; body: NoteList }
  | { status: 200; body: Visit }
  | { status: 200; body: CustomerRecord }
  | { status: 422; body: ValidationProblem }
  | { status: 401 | 403 | 404 | 409 | 500 | 503; body: Problem }
  // A body outside the contract, written as text so no contracts-layer type vouches for it.
  | { status: 200 | 201; raw: string };

export interface RecordedCall {
  method: string;
  url: string;
  body: unknown;
}

export type ReplySource = ActionReply | (() => Promise<ActionReply>);

// One reply source per "METHOD url"; a function can hold the answer back or serve a sequence.
export function stubActionApi(routes: Record<string, ReplySource>) {
  const calls: RecordedCall[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? "GET";
    const sent = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
    calls.push({ method, url, body: sent });
    const source = routes[`${method} ${url}`];
    if (source === undefined) {
      throw new Error(`Unexpected request ${method} ${url}`);
    }
    const reply = typeof source === "function" ? await source() : source;
    const text = "raw" in reply ? reply.raw : JSON.stringify(reply.body);
    return new Response(text, {
      status: reply.status,
      headers: { "content-type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

// Serves the replies in order, the last one repeating.
export function sequence(...replies: ActionReply[]): () => Promise<ActionReply> {
  let served = 0;
  return () => {
    const reply = replies[Math.min(served, replies.length - 1)];
    served += 1;
    return reply === undefined ? Promise.reject(new Error("no reply")) : Promise.resolve(reply);
  };
}

export function writes(calls: readonly RecordedCall[]): RecordedCall[] {
  return calls.filter((call) => call.method !== "GET");
}

// Synthetic values only (ADR-0005).
export const CUSTOMER_ID = "4d0e1b2a-3c4d-4e5f-8a6b-7c8d9e0f1a2b";
export const VISIT_ID = "0a1b2c3d-0000-4000-8000-0000000000a1";
export const NOTE_ID = "9c8b7a6d-0000-4000-8000-00000000ab01";
export const OTHER_NOTE_ID = "9c8b7a6d-0000-4000-8000-00000000ab02";

let counter = 0;

export function action(overrides: Partial<Action> = {}): Action {
  counter += 1;
  return {
    id: `5e6f7a8b-0000-4000-8000-${String(counter).padStart(12, "0")}`,
    note_id: NOTE_ID,
    customer_id: CUSTOMER_ID,
    description: "Zadzwonić w sprawie nawozu.",
    due_date: null,
    status: "to_do",
    overdue: false,
    created_at: "2026-11-20T09:15:00Z",
    by_manager: false,
    owner_name: "Anna Testowa",
    author_name: "Anna Testowa",
    owned_by_caller: true,
    authored_by_caller: true,
    ...overrides,
  };
}

export function change(overrides: Partial<ActionStatusChange> = {}): ActionStatusChange {
  return {
    from_status: "to_do",
    to_status: "in_progress",
    changed_at: "2026-11-21T10:00:00Z",
    by_manager: false,
    changer_name: "Anna Testowa",
    changed_by_caller: true,
    ...overrides,
  };
}

export const actionList = (...items: Action[]): ActionReply => ({ status: 200, body: { items } });
export const history = (...items: ActionStatusChange[]): ActionReply => ({
  status: 200,
  body: { items },
});

export const ACTIONS_URL = "/api/actions";

export function noteActionsUrl(noteId: string): string {
  return `/api/notes/${noteId}/actions`;
}

export function statusUrl(actionId: string): string {
  return `/api/actions/${actionId}/status`;
}

export function historyUrl(actionId: string): string {
  return `/api/actions/${actionId}/history`;
}

export const NOT_PERMITTED: ActionReply = { status: 403, body: { detail: "not permitted" } };
export const NOT_FOUND: ActionReply = { status: 404, body: { detail: "not found" } };
export const TRANSITION_REFUSED: ActionReply = {
  status: 409,
  body: { detail: "transition not allowed" },
};

export function rejectedAt(field: string): ActionReply {
  return {
    status: 422,
    body: { detail: [{ type: "value_error", loc: ["body", field], msg: "Value error" }] },
  };
}

export function note(overrides: Partial<Note> = {}): Note {
  return {
    id: NOTE_ID,
    customer_id: CUSTOMER_ID,
    visit_id: VISIT_ID,
    text: "Rozmowa o nawozach na wiosnę.",
    created_at: "2026-11-20T09:00:00Z",
    by_manager: false,
    author_name: "Anna Testowa",
    authored_by_caller: true,
    ...overrides,
  };
}

export function visit(): Visit {
  return {
    id: VISIT_ID,
    customer: {
      id: CUSTOMER_ID,
      name: "Gospodarstwo Pod Lipą",
      street: "Polna 7",
      postal_code: "00-950",
      town: "Kłodawa",
      voivodeship: null,
      county: null,
    },
    starts_at: "2026-11-20T09:00:00Z",
    ends_at: "2026-11-20T10:00:00Z",
    own_address: null,
    state: "held",
    moved: false,
    unsynchronised: false,
  };
}
