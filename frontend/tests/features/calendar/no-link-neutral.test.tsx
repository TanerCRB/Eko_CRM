import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  ACTION_MARKER,
  CUSTOMER_MARKER,
  linkCalls,
  linkState,
  openApp,
  statusReads,
  VISIT_CUSTOMER_MARKER,
} from "../../support/calendar-link-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-01 K-04 (SPA half; ACC-2): with no account linked every page renders its own content,
// none redirects to linking or asks for a link, and no reconnect notice appears; the Google
// Calendar screen shows only the neutral "not linked" status.
inDeviceZone();

const NOTICE = "Połącz ponownie Kalendarz Google";

const PAGES = [
  ["/", "Pulpit", ACTION_MARKER],
  ["/klienci", "Klienci", CUSTOMER_MARKER],
  ["/wizyty", "Wizyty", VISIT_CUSTOMER_MARKER],
  ["/moj-dzien", "Mój dzień", VISIT_CUSTOMER_MARKER],
  ["/zadania", "Zadania", ACTION_MARKER],
] as const;

let close: (() => void) | undefined;
let assign: MockInstance<(url: string) => void>;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("K-04: without a link the application works and shows a neutral status", () => {
  it.each(PAGES)("%s renders its content, stays put and shows no notice", async (path, heading, marker) => {
    const app = openApp(path, linkState("not_linked"));
    close = app.unmount;

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
    expect(await screen.findAllByText(marker, { exact: false })).not.toHaveLength(0);
    await waitFor(() => {
      expect(statusReads(app.calls)).toBeGreaterThan(0);
    });
    expect(window.location.pathname).toBe(path);
    expect(assign).not.toHaveBeenCalled();
    expect(linkCalls(app.calls).every((call) => call.method === "GET")).toBe(true);
    expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
    expect(screen.queryByText(/połącz ponownie/i)).toBeNull();
  });

  it("the Google Calendar screen says 'not linked' and offers a link, never a reconnect", async () => {
    const app = openApp("/kalendarz-google", linkState("not_linked"));
    close = app.unmount;

    await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" });
    const main = screen.getByRole("main");
    expect(await within(main).findByText("Nie połączono")).toBeVisible();
    expect(within(main).getByRole("button", { name: "Połącz z Google" })).toBeEnabled();
    expect(screen.queryByText(/połącz ponownie/i)).toBeNull();
    expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
    expect(assign).not.toHaveBeenCalled();
  });
});
