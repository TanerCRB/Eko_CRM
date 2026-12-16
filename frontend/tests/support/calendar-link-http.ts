import { act } from "@testing-library/react";
import { vi } from "vitest";
import type { Action, ActionList, ActionReminders } from "../../src/api/actions";
import type { Problem, SessionInfo } from "../../src/api/auth";
import type {
  CalendarRead,
  LinkStart,
  LinkState,
  LinkStatusRead,
  Unlinked,
} from "../../src/api/calendarLink";
import type { CustomerList, ValidationProblem } from "../../src/api/customers";
import type { RepList } from "../../src/api/reps";
import type { Visit, VisitList } from "../../src/api/visits";
import { mount } from "../../src/mount";
import { action } from "./actions-http";
import { FARM, visit } from "./visits-http";
import { clockAt } from "./zone";

// EKO-5-01: the signed-in app with every answer stubbed by "METHOD pathname" (the query left out,
// so a screen's dated reads need no per-test stub), each request recorded with the address bar as it
// stood when the request left. Bodies are typed by the contracts layer, so a contract change
// breaks the stubs at compile time. Synthetic values only (ADR-0005).

export type CalendarReply =
  | { status: 200; body: LinkState }
  | { status: 200; body: LinkStatusRead }
  | { status: 200; body: CalendarRead }
  | { status: 200; body: LinkStart }
  | { status: 200; body: Unlinked }
  | { status: 200; body: SessionInfo }
  | { status: 200; body: CustomerList }
  | { status: 200; body: VisitList }
  | { status: 200; body: Visit }
  | { status: 200; body: ActionList }
  | { status: 200; body: Action }
  | { status: 200; body: ActionReminders }
  | { status: 200; body: RepList }
  | { status: 401 | 403 | 404 | 409 | 422 | 500 | 503; body: Problem }
  | { status: 422; body: ValidationProblem }
  // A body outside the contract, written as text so no contracts-layer type vouches for it.
  | { status: 200; raw: string }
  | "network-error";

export type CalendarSource = CalendarReply | (() => Promise<CalendarReply>);

export interface SentRequest {
  method: string;
  url: string;
  body: unknown;
  // `location.href` at the moment the request was sent.
  addressBar: string;
}

export const SESSION_URL = "/api/auth/session";
export const LINK_URL = "/api/calendar-link";
export const LINK_START_URL = "/api/calendar-link/start";
export const LINK_COMPLETE_URL = "/api/calendar-link/complete";
export const LINK_READ_URL = "/api/calendar-link/read";
export const CUSTOMERS_URL = "/api/customers";
export const VISITS_PERIOD_URL = "/api/visits/period";
export const VISITS_URL = "/api/visits";
export const ACTIONS_URL = "/api/actions";
export const REMINDERS_URL = "/api/reminders";
export const REPS_URL = "/api/reps";

// Planted values a page shows; none of them may appear in the reconnect notice.
export const CUSTOMER_MARKER = "Gospodarstwo Znacznik-Klient-7Q";
export const ACTION_MARKER = "Zadanie Znacznik-Akcja-7Q";
export const VISIT_CUSTOMER_MARKER = FARM.name;

export const linkState = (status: LinkState["status"]): CalendarReply => ({
  status: 200,
  body: { status },
});

export const problem = (
  status: 401 | 403 | 404 | 409 | 422 | 500 | 503,
  detail: string,
): CalendarReply => ({ status, body: { detail } });

export function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0501", name: "Anna Testowa", roles };
}

// The instant the app's clock is frozen at; `pageData` plants its visit in this same week, so a
// screen reading "the current week" always shows it, whatever day the suite really runs on.
export const FROZEN_NOW = "2026-12-03T12:00:00Z";

// What every screen of the app reads, each answer carrying a planted marker.
export function pageData(): Record<string, CalendarSource> {
  const planned = visit("2026-12-04T09:00:00Z", "2026-12-04T10:00:00Z", "planned");
  return {
    [`GET ${CUSTOMERS_URL}`]: {
      status: 200,
      body: {
        items: [
          {
            id: "5e6f7a8b-0000-4000-8000-000000050101",
            name: CUSTOMER_MARKER,
            country: "PL",
            archived: false,
          },
        ],
      },
    },
    [`GET ${VISITS_PERIOD_URL}`]: { status: 200, body: { items: [planned] } },
    [`GET ${VISITS_URL}`]: { status: 200, body: { items: [planned] } },
    [`GET ${ACTIONS_URL}`]: {
      status: 200,
      body: { items: [action({ description: ACTION_MARKER })] },
    },
    [`GET ${REPS_URL}`]: { status: 200, body: { items: [] } },
    [`GET ${REMINDERS_URL}`]: {
      status: 200,
      body: { count: 1, items: [action({ description: ACTION_MARKER })] },
    },
  };
}

// Serves the replies in order, the last one repeating.
export function inOrder(...served: CalendarReply[]): () => Promise<CalendarReply> {
  let index = 0;
  return () => {
    const reply = served[Math.min(index, served.length - 1)];
    index += 1;
    return reply === undefined ? Promise.reject(new Error("no reply")) : Promise.resolve(reply);
  };
}

export function deferredReply() {
  let resolve: (reply: CalendarReply) => void = () => undefined;
  const promise = new Promise<CalendarReply>((settle) => {
    resolve = settle;
  });
  return { promise, resolve };
}

export function stubCalendarApp(routes: Record<string, CalendarSource>) {
  const calls: SentRequest[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const method = init?.method ?? "GET";
    const sent = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
    calls.push({ method, url, body: sent, addressBar: window.location.href });
    const pathname = new URL(url, "http://localhost").pathname;
    const source = routes[`${method} ${pathname}`];
    if (source === undefined) {
      throw new Error(`Unexpected request ${method} ${url}`);
    }
    const reply = typeof source === "function" ? await source() : source;
    if (reply === "network-error") {
      throw new TypeError("Failed to fetch");
    }
    const text = "raw" in reply ? reply.raw : JSON.stringify(reply.body);
    return new Response(text, {
      status: reply.status,
      headers: { "content-type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export function linkCalls(calls: readonly SentRequest[]): SentRequest[] {
  return calls.filter((call) => new URL(call.url, "http://localhost").pathname.startsWith(LINK_URL));
}

export function statusReads(calls: readonly SentRequest[]): number {
  return calls.filter((call) => call.method === "GET" && call.url === LINK_URL).length;
}

// Mounts the page entry (StrictMode, session gate and all) at `href`, signed in with `roles`.
export function openApp(
  href: string,
  status: CalendarSource,
  { roles = ["rep"], routes = {} }: {
    roles?: SessionInfo["roles"];
    routes?: Record<string, CalendarSource>;
  } = {},
) {
  const stub = stubCalendarApp({
    [`GET ${SESSION_URL}`]: { status: 200, body: session(roles) },
    [`GET ${LINK_URL}`]: status,
    ...pageData(),
    ...routes,
  });
  clockAt(FROZEN_NOW);
  window.history.replaceState(null, "", href);
  document.body.innerHTML = '<div id="root"></div>';
  let unmount: () => void = () => undefined;
  act(() => {
    unmount = mount(document);
  });
  return {
    ...stub,
    unmount: () => {
      act(() => {
        unmount();
      });
      vi.useRealTimers();
    },
  };
}
