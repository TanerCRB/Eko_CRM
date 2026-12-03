import { vi } from "vitest";
import type { Action, ActionReminders } from "../../src/api/actions";
import type { SessionInfo } from "../../src/api/auth";
import type { ActionReply } from "./actions-http";

// Bodies are typed by the contracts layer, so a contract change breaks the stubs at compile time.
export type AppReply =
  | ActionReply
  | { status: 200; body: ActionReminders }
  | { status: 200; body: SessionInfo };

export interface RecordedCall {
  method: string;
  url: string;
  body: unknown;
}

export type AppReplySource = AppReply | (() => Promise<AppReply>);

export const REMINDERS_URL = "/api/reminders";
export const SESSION_URL = "/api/auth/session";

// One reply source per "METHOD url"; a function can hold the answer back or serve a sequence.
// Every request is recorded, so a test counts the reminders reads apart from every other read.
export function stubAppApi(routes: Record<string, AppReplySource>) {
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

// The server's answer: the count is the server's, equal to the list as the contract says.
export function reminders(...items: Action[]): AppReply {
  return { status: 200, body: { count: items.length, items } };
}

// Serves the replies in order, the last one repeating.
export function replies(...served: AppReply[]): () => Promise<AppReply> {
  let index = 0;
  return () => {
    const reply = served[Math.min(index, served.length - 1)];
    index += 1;
    return reply === undefined ? Promise.reject(new Error("no reply")) : Promise.resolve(reply);
  };
}

export function remindersReads(calls: readonly RecordedCall[]): number {
  return calls.filter((call) => call.method === "GET" && call.url === REMINDERS_URL).length;
}

export function readsOf(calls: readonly RecordedCall[], url: string): number {
  return calls.filter((call) => call.method === "GET" && call.url === url).length;
}

export function deferredReply() {
  let resolve: (reply: AppReply) => void = () => undefined;
  const promise = new Promise<AppReply>((settle) => {
    resolve = settle;
  });
  return { promise, resolve };
}
