import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LINK_URL, linkState, pageData, session, SESSION_URL, stubCalendarApp } from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 R-01, added by QA: the fix's own test abandons a pending "Znajdź klienta" request
// through a nav link only. The developer names Back (popstate) as untested. Here the request is
// abandoned by Back before the lazy list mounts. Two later arrivals at /klienci are checked:
// - the Klienci item;
// - Forward, the history entry the trigger itself pushed.
// Neither may focus the search (I-1: used once; Back/Forward does not re-focus). The contrast in
// eko142-r01-abandoned-find-customer.test.tsx (the trigger left to reach the list focuses the
// search) is the same fresh app with Back removed.
inDeviceZone();

const SEARCH = "Szukaj klientów";

let unmount: (() => void) | undefined;

beforeEach(async () => {
  vi.resetModules();
  const { pageNavigation } = await import("../src/api/navigation");
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  act(() => unmount?.());
  unmount = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// The page entry from a fresh module registry: the customers chunk is not loaded yet, so the
// window between the request and the list's mount is real.
async function freshApp() {
  stubCalendarApp({
    [`GET ${SESSION_URL}`]: { status: 200, body: session(["rep"]) },
    [`GET ${LINK_URL}`]: linkState("linked"),
    ...pageData(),
  });
  const { mount } = await import("../src/mount");
  window.history.replaceState(null, "", "/");
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
  await screen.findByRole("heading", { level: 1, name: "Pulpit" });
}

function navigation(): HTMLElement {
  return screen.getByRole("navigation", { name: "Nawigacja główna" });
}

function trigger(): HTMLElement {
  return within(screen.getByRole("banner")).getByRole("button", { name: "Znajdź klienta" });
}

// "Znajdź klienta", then Back before the lazy list has mounted; resolves once back on "/".
async function triggerThenBack() {
  act(() => {
    fireEvent.click(trigger());
  });
  expect(window.location.pathname).toBe("/klienci");
  expect(screen.queryByRole("searchbox", { name: SEARCH })).toBeNull();
  const back = new Promise<void>((done) => {
    window.addEventListener("popstate", () => { done(); }, { once: true });
  });
  window.history.back();
  await act(async () => {
    await back;
  });
  expect(window.location.pathname).toBe("/");
  expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
}

describe("R-01 (QA): a request abandoned by Back is dropped", () => {
  it("trigger, Back before the list mounts, then the Klienci item: focus is not in the search", async () => {
    await freshApp();
    await triggerThenBack();

    fireEvent.click(within(navigation()).getByRole("link", { name: "Klienci" }));

    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(window.location.pathname).toBe("/klienci");
    expect(searchbox).not.toHaveFocus();
  });

  it("trigger, Back before the list mounts, then Forward: focus is not in the search", async () => {
    await freshApp();
    await triggerThenBack();

    const forward = new Promise<void>((done) => {
      window.addEventListener("popstate", () => { done(); }, { once: true });
    });
    window.history.forward();
    await act(async () => {
      await forward;
    });

    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(window.location.pathname).toBe("/klienci");
    expect(searchbox).not.toHaveFocus();
  });
});
