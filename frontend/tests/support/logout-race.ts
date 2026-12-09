import { act, screen, waitFor } from "@testing-library/react";
import { vi, type MockInstance } from "vitest";
import type { LoggedOut, SessionInfo } from "../../src/api/auth";
import {
  LINK_URL,
  linkState,
  pageData,
  problem,
  session,
  SESSION_URL,
  type CalendarReply,
  type SentRequest,
} from "./calendar-link-http";
import { clockAt } from "./zone";

// EKO-1-43: the signed-in page entry with chosen shell requests held until the test answers them,
// so a 401 can be placed exactly before, during or after the logout. Each test loads the app from
// a fresh module registry, so no state of the SPA's modules (the logout latch included) carries
// over from an earlier test. Bodies are typed by the contracts layer; values are synthetic.

export type ShellReply = CalendarReply | { status: 200; body: LoggedOut };
type ShellSource = ShellReply | ((url: URL) => ShellReply | Promise<ShellReply>);

export const LOGOUT_URL = "/api/auth/logout";
export const CUSTOMERS_KEY = "GET /api/customers";
export const REMINDERS_KEY = "GET /api/reminders";
export const VISITS_PERIOD_KEY = "GET /api/visits/period";
export const LINK_KEY = `GET ${LINK_URL}`;
export const LOGOUT_KEY = `POST ${LOGOUT_URL}`;

export const expired: ShellReply = problem(401, "not authenticated");
export const loggedOut: ShellReply = { status: 200, body: { status: "logged_out" } };
export const logoutUnavailable: ShellReply = problem(503, "temporarily unavailable");

export const LOGOUT_FAILED_TEXT = "Nie udało się wylogować. Spróbuj ponownie.";

// What `pageData` answers a shell read with when the test does not hold it.
export function usualAnswer(key: string): ShellReply {
  const answer = pageData()[key];
  if (answer === undefined || typeof answer === "function") {
    throw new Error(`No plain answer for ${key}`);
  }
  return answer;
}

// Parks the requests it serves until `answer`; once `limit` are parked, later ones get `rest`.
export function held(limit = Number.POSITIVE_INFINITY, rest?: ShellReply, only?: (url: URL) => boolean) {
  const parked: ((reply: ShellReply) => void)[] = [];
  let served = 0;
  const source = (url: URL): ShellReply | Promise<ShellReply> => {
    if ((only !== undefined && !only(url)) || served >= limit) {
      if (rest === undefined) {
        throw new Error(`Nothing to answer ${url.pathname}${url.search} with`);
      }
      return rest;
    }
    served += 1;
    return new Promise<ShellReply>((resolve) => {
      parked.push(resolve);
    });
  };
  return {
    source,
    count: () => parked.length,
    answer(reply: ShellReply) {
      for (const resolve of parked.splice(0)) {
        resolve(reply);
      }
    },
  };
}

// Serves the replies in order, the last one repeating.
export function inTurn(...replies: ShellReply[]) {
  let index = 0;
  return (): ShellReply => {
    const reply = replies[Math.min(index, replies.length - 1)];
    index += 1;
    if (reply === undefined) {
      throw new Error("no reply");
    }
    return reply;
  };
}

function stubShell(routes: Record<string, ShellSource>) {
  const calls: SentRequest[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? "GET";
      calls.push({ method, url: href, body: undefined, addressBar: window.location.href });
      const url = new URL(href, "http://localhost");
      const source = routes[`${method} ${url.pathname}`];
      if (source === undefined) {
        throw new Error(`Unexpected request ${method} ${href}`);
      }
      const reply = typeof source === "function" ? await source(url) : source;
      if (reply === "network-error") {
        throw new TypeError("Failed to fetch");
      }
      const text = "raw" in reply ? reply.raw : JSON.stringify(reply.body);
      return new Response(text, {
        status: reply.status,
        headers: { "content-type": "application/json" },
      });
    }),
  );
  return calls;
}

export interface OpenShell {
  calls: SentRequest[];
  // Every `pageNavigation.assign` the SPA made, in order.
  navigations: () => string[];
  unmount: () => void;
}

// Mounts the page entry (StrictMode, session gate and all) at `href` from a fresh module registry.
// `sessionReply` replaces the signed-in session read, e.g. with a 403 for the no-role screen.
export async function openShell(
  href: string,
  routes: Record<string, ShellSource>,
  { roles = ["rep"], sessionReply }: { roles?: SessionInfo["roles"]; sessionReply?: ShellReply } = {},
): Promise<OpenShell> {
  vi.resetModules();
  const { pageNavigation } = await import("../../src/api/navigation");
  const assign: MockInstance<(url: string) => void> = vi
    .spyOn(pageNavigation, "assign")
    .mockImplementation(() => undefined);
  const { mount } = await import("../../src/mount");
  const calls = stubShell({
    [`GET ${SESSION_URL}`]: sessionReply ?? { status: 200, body: session(roles) },
    [LINK_KEY]: linkState("linked"),
    [LOGOUT_KEY]: loggedOut,
    ...pageData(),
    ...routes,
  });
  clockAt("2026-12-03T12:00:00Z");
  window.history.replaceState(null, "", href);
  document.body.innerHTML = '<div id="root"></div>';
  let unmount: () => void = () => undefined;
  act(() => {
    unmount = mount(document);
  });
  return {
    calls,
    navigations: () => assign.mock.calls.map(([url]) => url),
    unmount: () => {
      act(() => {
        unmount();
      });
      vi.useRealTimers();
    },
  };
}

export function logoutButton(): HTMLElement {
  return screen.getByRole("button", { name: "Wyloguj się" });
}

// Lets every answer already released travel through the client and into the screen.
export async function settle(): Promise<void> {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 50));
  });
}

export async function untilParked(hold: { count: () => number }, count = 1): Promise<void> {
  await waitFor(() => {
    if (hold.count() < count) {
      throw new Error(`waiting for ${String(count)} held request(s), have ${String(hold.count())}`);
    }
  });
}

export function logoutsSent(calls: readonly SentRequest[]): number {
  return calls.filter((call) => call.method === "POST" && call.url === LOGOUT_URL).length;
}
