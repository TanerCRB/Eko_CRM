import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CUSTOMERS_KEY,
  expired,
  held,
  LOGOUT_FAILED_TEXT,
  LOGOUT_KEY,
  logoutButton,
  logoutUnavailable,
  openShell,
  REMINDERS_KEY,
  settle,
  untilParked,
  usualAnswer,
  type OpenShell,
} from "../../support/logout-race";
import { inDeviceZone } from "../../support/zone";

// EKO-1-43 K-05 (prohibition): a 401 for a user who did not log out, or whose logout failed
// (gate 1, G-3 A), still starts one login carrying that user's own path and query.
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
const remindersAnswer = usualAnswer(REMINDERS_KEY);

// The address bar percent-encodes the diacritics as UTF-8; return_to then encodes the whole path.
const PATHS = [
  ["/klienci?x=1", "/api/auth/login?return_to=%2Fklienci%3Fx%3D1"],
  ["/klienci", "/api/auth/login?return_to=%2Fklienci"],
  [
    "/klienci?q=Żółć&x=1",
    "/api/auth/login?return_to=%2Fklienci%3Fq%3D%25C5%25BB%25C3%25B3%25C5%2582%25C4%2587%26x%3D1",
  ],
] as const;

async function signedInShell(href: string, routes: Parameters<typeof openShell>[1]): Promise<OpenShell> {
  shell = await openShell(href, routes);
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
  return shell;
}

function returnTo(loginStart: string): string | null {
  return new URL(loginStart, "http://localhost").searchParams.get("return_to");
}

describe("K-05: an expired-session 401 without a logout keeps the user's own path and query", () => {
  it.each(PATHS)("on %s: exactly one login start, carrying that page", async (href, loginStart) => {
    const shellRequest = held(1, listAnswer);
    const page = await signedInShell(href, { [CUSTOMERS_KEY]: shellRequest.source });
    await untilParked(shellRequest);

    shellRequest.answer(expired);
    await settle();

    expect(page.navigations()).toEqual([loginStart]);
    expect(returnTo(loginStart)).toBe(window.location.pathname + window.location.search);
  });

  it("the diacritics in the query come back unchanged once the login's return_to is read", () => {
    const loginStart = PATHS[2][1];
    const back = new URL(returnTo(loginStart) ?? "", "http://localhost");

    expect(back.pathname).toBe("/klienci");
    expect(back.searchParams.get("q")).toBe("Żółć");
    expect(back.searchParams.get("x")).toBe("1");
  });
});

describe("K-05 / G-3 A: a 401 after a failed logout is an expired session", () => {
  it.each(PATHS)("on %s: exactly one login start, carrying that page", async (href, loginStart) => {
    const shellRequest = held(1, listAnswer);
    const page = await signedInShell(href, {
      [CUSTOMERS_KEY]: shellRequest.source,
      [LOGOUT_KEY]: logoutUnavailable,
    });
    await untilParked(shellRequest);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    expect(await screen.findByText(LOGOUT_FAILED_TEXT)).toBeInTheDocument();
    shellRequest.answer(expired);
    await settle();

    expect(page.navigations()).toEqual([loginStart]);
  });
});

describe("G-6 (i): a 401 that arrived while the logout POST was in flight, before the logout failed", () => {
  it("is dropped; a later 401 still starts one login with the user's own page", async () => {
    const duringLogout = held(1, listAnswer);
    const afterFailure = held(1, remindersAnswer);
    const logoutPost = held();
    const page = await signedInShell("/klienci?x=1", {
      [CUSTOMERS_KEY]: duringLogout.source,
      [REMINDERS_KEY]: afterFailure.source,
      [LOGOUT_KEY]: logoutPost.source,
    });
    await untilParked(duringLogout);
    await untilParked(afterFailure);

    const user = userEvent.setup({ delay: null });
    await user.click(logoutButton());
    await untilParked(logoutPost);
    duringLogout.answer(expired);
    await settle();
    logoutPost.answer(logoutUnavailable);
    expect(await screen.findByText(LOGOUT_FAILED_TEXT)).toBeInTheDocument();
    await settle();
    expect(page.navigations()).toEqual([]);

    afterFailure.answer(expired);
    await settle();

    expect(page.navigations()).toEqual(["/api/auth/login?return_to=%2Fklienci%3Fx%3D1"]);
  });
});
