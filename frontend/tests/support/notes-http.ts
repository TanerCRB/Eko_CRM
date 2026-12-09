import { vi } from "vitest";
import type { Problem } from "../../src/api/auth";
import type { CustomerRecord, ValidationProblem } from "../../src/api/customers";
import type { Note, NoteList } from "../../src/api/notes";
import type { Visit } from "../../src/api/visits";

// Bodies are typed by the contracts layer, so a contract change breaks the stubs at compile time.
export type NoteReply =
  | { status: 200; body: NoteList }
  | { status: 200 | 201; body: Note }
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

// One reply source per "METHOD url"; a function can hold the answer back or serve a sequence.
export type ReplySource = NoteReply | (() => Promise<NoteReply>);

export function stubNoteApi(routes: Record<string, ReplySource>) {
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
export function sequence(...replies: NoteReply[]): () => Promise<NoteReply> {
  let served = 0;
  return () => {
    const reply = replies[Math.min(served, replies.length - 1)];
    served += 1;
    return reply === undefined
      ? Promise.reject(new Error("no reply"))
      : Promise.resolve(reply);
  };
}

export const noteList = (...items: Note[]): NoteReply => ({ status: 200, body: { items } });

// Synthetic values only (ADR-0005).
export const CUSTOMER_ID = "4d0e1b2a-3c4d-4e5f-8a6b-7c8d9e0f1a2b";
export const VISIT_ID = "0a1b2c3d-0000-4000-8000-0000000000a1";
export const OTHER_VISIT_ID = "0a1b2c3d-0000-4000-8000-0000000000a2";

let counter = 0;

export function note(overrides: Partial<Note> = {}): Note {
  counter += 1;
  return {
    id: `9c8b7a6d-0000-4000-8000-${String(counter).padStart(12, "0")}`,
    customer_id: CUSTOMER_ID,
    visit_id: VISIT_ID,
    text: "Rozmowa o nawozach na wiosnę.",
    created_at: "2026-11-20T09:15:00Z",
    by_manager: false,
    author_name: "Anna Testowa",
    authored_by_caller: true,
    ...overrides,
  };
}

export function visitNotesUrl(visitId: string): string {
  return `/api/visits/${visitId}/notes`;
}

export function customerNotesUrl(customerId: string): string {
  return `/api/customers/${customerId}/notes`;
}

export function noteUrl(noteId: string): string {
  return `/api/notes/${noteId}`;
}

export const NOT_PERMITTED: NoteReply = { status: 403, body: { detail: "not permitted" } };
export const NOT_FOUND: NoteReply = { status: 404, body: { detail: "not found" } };
export const TEXT_REJECTED: NoteReply = {
  status: 422,
  body: {
    detail: [{ type: "value_error", loc: ["body", "text"], msg: "Value error, a text is required" }],
  },
};

export const FARM_RECORD: CustomerRecord = {
  id: CUSTOMER_ID,
  name: "Gospodarstwo Pod Lipą",
  country: "PL",
  contacts: [],
  street: "Polna 7",
  postal_code: "00-950",
  town: "Kłodawa",
  voivodeship: null,
  county: null,
  tax_id: null,
  archived: false,
};

export function visitOn(state: Visit["state"], id: string = VISIT_ID): Visit {
  return {
    id,
    customer: {
      id: CUSTOMER_ID,
      name: FARM_RECORD.name,
      street: FARM_RECORD.street,
      postal_code: FARM_RECORD.postal_code,
      town: FARM_RECORD.town,
      voivodeship: null,
      county: null,
    },
    starts_at: "2026-11-20T09:00:00Z",
    ends_at: "2026-11-20T10:00:00Z",
    own_address: null,
    state,
    moved: false,
    unsynchronised: false,
  };
}
