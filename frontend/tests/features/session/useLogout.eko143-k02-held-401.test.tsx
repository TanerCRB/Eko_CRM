import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import {
  CUSTOMERS_KEY,
  expired,
  held,
  inTurn,
  LINK_KEY,
  LOGOUT_FAILED_TEXT,
  LOGOUT_KEY,
  LOGOUT_URL,
  loggedOut,
  logoutButton,
  logoutsSent,
  logoutUnavailable,
  openShell,
  REMINDERS_KEY,
  settle,
  untilParked,
  usualAnswer,
  VISITS_PERIOD_KEY,
  type OpenShell,
} from "../../support/logout-race";
import { linkState } from "../../support/calendar-link-http";
import { inDeviceZone } from "../../support/zone";

// EKO-1-43 K-02 (level 1): after a successful logout the only navigation the SPA asks for is the
// full load of "/", even when a shell request the user's page sent answers 401 during the logout.
// Before the fix such a 401 started a login carrying the page the user left, and that login
// replaced the load of "/" (docs/evidence/EKO-1-43/README.md).
inDeviceZone();

let shell: OpenShell | undefined;

afterEach(() => {
  shell?.unmount();
  shell = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const listAnswer = usualAnswer(CUSTOMERS_KEY);

async function signedInShell(
  href: string,
  routes: Parameters<typeof openShell>[1],
  roles: SessionInfo["roles"] = ["rep"],
): Promise<OpenShell> {
  shell = await openShell(href, routes, { roles });
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
  return shell;
}

const PAGES = [
  ["/", REMINDERS_KEY],
  ["/klienci", CUSTOMERS_KEY],
  ["/klienci?x=1", CUSTOMERS_KEY],
  ["/wizyty", VISITS_PERIOD_KEY],
] as const;
const ROLES: [string, SessionInfo["roles"]][] = [
  ["rep", ["rep"]],
  ["manager", ["manager"]],
];
const CASES = PAGES.flatMap(([href, key]) => ROLES.map(([who, roles]) => [href, key, who, roles] as const));

describe("K-02: a held shell request answering 401 after the logout answer starts no login from the page left", () => {
  it.each(CASES)("on %s (held %s), %s session: navigations after the click are exactly ['/']", async (href, key, _who, roles) => {
    const shellRequest = held(1, usualAnswer(key));
    const page = await signedInShell(href, { [key]: shellRequest.source }, roles);
    await untilParked(shellRequest);
    expect(page.navigations()).toEqual([]);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    await waitFor(() => {
      expect(page.navigations()).toContain("/");
    });
    shellRequest.answer(expired);
    await settle();

    expect(page.navigations()).toEqual(["/"]);
  });
});

describe("K-02 edges: order of arrival", () => {
  it("(a) a 401 that arrives while the logout POST is in flight starts no login; the logout then loads '/'", async () => {
    const shellRequest = held(1, listAnswer);
    const logoutPost = held();
    const page = await signedInShell("/klienci?x=1", {
      [CUSTOMERS_KEY]: shellRequest.source,
      [LOGOUT_KEY]: logoutPost.source,
    });
    await untilParked(shellRequest);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    await untilParked(logoutPost);
    shellRequest.answer(expired);
    await settle();
    expect(page.navigations()).toEqual([]);

    logoutPost.answer(loggedOut);
    await waitFor(() => {
      expect(page.navigations()).toContain("/");
    });
    await settle();
    expect(page.navigations()).toEqual(["/"]);
  });

  it("(c) a search request sent after the click, answering 401, starts no login", async () => {
    const search = held(Number.POSITIVE_INFINITY, listAnswer, (url) => url.searchParams.get("q") === "Kowal");
    const page = await signedInShell("/klienci?x=1", { [CUSTOMERS_KEY]: search.source });
    const box = await screen.findByRole("searchbox", { name: "Szukaj klientów" });

    const user = userEvent.setup({ delay: null });
    await user.type(box, "Kowal");
    await user.click(logoutButton());
    await untilParked(search);
    const order = page.calls.map((call) => (call.url === LOGOUT_URL ? "logout" : new URL(call.url, "http://localhost").searchParams.get("q")));
    expect(order.indexOf("logout")).toBeGreaterThanOrEqual(0);
    expect(order.indexOf("Kowal")).toBeGreaterThan(order.indexOf("logout"));
    search.answer(expired);
    await settle();

    expect(page.navigations()).toEqual(["/"]);
  });

  it("several held shell requests all answering 401 start no login", async () => {
    const list = held(Number.POSITIVE_INFINITY);
    const reminders = held(Number.POSITIVE_INFINITY);
    const link = held(Number.POSITIVE_INFINITY);
    const page = await signedInShell("/klienci?x=1", {
      [CUSTOMERS_KEY]: list.source,
      [REMINDERS_KEY]: reminders.source,
      [LINK_KEY]: link.source,
    });
    await untilParked(list);
    await untilParked(reminders);
    await untilParked(link);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    await waitFor(() => {
      expect(page.navigations()).toContain("/");
    });
    list.answer(expired);
    reminders.answer(expired);
    link.answer(expired);
    await settle();

    expect(page.navigations()).toEqual(["/"]);
  });

  it("the logout POST answering 401 (already logged out) with another 401 still loads only '/'", async () => {
    const shellRequest = held(1, listAnswer);
    const logoutPost = held();
    const page = await signedInShell("/klienci?x=1", {
      [CUSTOMERS_KEY]: shellRequest.source,
      [LOGOUT_KEY]: logoutPost.source,
    });
    await untilParked(shellRequest);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    await untilParked(logoutPost);
    shellRequest.answer(expired);
    logoutPost.answer(expired);
    await waitFor(() => {
      expect(page.navigations()).toContain("/");
    });
    await settle();

    expect(page.navigations()).toEqual(["/"]);
  });

  it("a failed logout followed by a successful retry, then a 401, loads only '/'", async () => {
    const shellRequest = held(1, listAnswer);
    const page = await signedInShell("/klienci?x=1", {
      [CUSTOMERS_KEY]: shellRequest.source,
      [LOGOUT_KEY]: inTurn(logoutUnavailable, loggedOut),
    });
    await untilParked(shellRequest);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    expect(await screen.findByText(LOGOUT_FAILED_TEXT)).toBeInTheDocument();
    expect(page.navigations()).toEqual([]);
    await user.click(logoutButton());
    await waitFor(() => {
      expect(page.navigations()).toContain("/");
    });
    shellRequest.answer(expired);
    await settle();

    expect(page.navigations()).toEqual(["/"]);
    expect(logoutsSent(page.calls)).toBe(2);
  });
});

describe("K-02 edge: the no-role screen", () => {
  it("its logout still loads '/' and nothing else", async () => {
    const page = await openShell(
      "/klienci?x=1",
      { [LINK_KEY]: linkState("linked") },
      { sessionReply: { status: 403, body: { detail: "no application role" } } },
    );
    shell = page;
    const button = await screen.findByRole("button", { name: "Wyloguj się" });
    expect(screen.queryByRole("navigation", { name: "Nawigacja główna" })).not.toBeInTheDocument();

    const user = userEvent.setup({ delay: null });
    await user.click(button);
    await waitFor(() => {
      expect(page.navigations()).toContain("/");
    });
    await act(async () => {
      await Promise.resolve();
    });

    expect(page.navigations()).toEqual(["/"]);
  });
});
