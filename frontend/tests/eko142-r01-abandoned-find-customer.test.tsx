import { act, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { linkState, stubCalendarApp, pageData, session, SESSION_URL, LINK_URL } from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 R-01 (Reviewer): a "Znajdź klienta" request abandoned by navigating away before the
// lazy customer list mounts must not focus the search on a later, ordinary arrival at /klienci
// (I-1: consumed once). Each test loads the app afresh, so the customers chunk is not loaded yet
// and the window between the request and the list's mount is real.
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

// The page entry from a fresh module registry: no lazy destination has been loaded yet.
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

describe("R-01: a request abandoned before the list mounts is dropped", () => {
  it("trigger from /, Wizyty before the list mounts, then the Klienci item: focus is not in the search", async () => {
    await freshApp();

    act(() => {
      fireEvent.click(trigger());
      // Before the lazy customers chunk can resolve: the list has not mounted.
      expect(screen.queryByRole("searchbox", { name: SEARCH })).toBeNull();
      fireEvent.click(within(navigation()).getByRole("link", { name: "Wizyty" }));
    });
    expect(await screen.findByRole("heading", { level: 1, name: "Wizyty" })).toBeVisible();
    fireEvent.click(within(navigation()).getByRole("link", { name: "Klienci" }));

    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(window.location.pathname).toBe("/klienci");
    expect(searchbox).not.toHaveFocus();
  });

  it("contrast: the same fresh app, the trigger left to reach the list, focuses the search", async () => {
    await freshApp();

    act(() => {
      fireEvent.click(trigger());
      expect(screen.queryByRole("searchbox", { name: SEARCH })).toBeNull();
    });

    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await vi.waitFor(() => {
      expect(searchbox).toHaveFocus();
    });
    expect(window.location.pathname).toBe("/klienci");
  });
});
