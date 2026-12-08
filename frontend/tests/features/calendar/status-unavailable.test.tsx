import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  ACTION_MARKER,
  CUSTOMER_MARKER,
  type CalendarReply,
  linkCalls,
  linkState,
  openApp,
  problem,
  statusReads,
  VISIT_CUSTOMER_MARKER,
} from "../../support/calendar-link-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-01 K-04 (SPA half) and K-03 (SPA half; Q-G3 A): a status read the server refuses with
// 403 or 500, one answered outside the contract, or one lost at the network level leaves every
// page rendered with neither a notice nor an error; a session holding no `rep` sees no link UI
// and never calls the link endpoints.
inDeviceZone();

const NOTICE = "Połącz ponownie Kalendarz Google";

const PAGES = [
  ["/", "Pulpit", ACTION_MARKER],
  ["/klienci", "Klienci", CUSTOMER_MARKER],
  ["/wizyty", "Wizyty", VISIT_CUSTOMER_MARKER],
  ["/moj-dzien", "Mój dzień", VISIT_CUSTOMER_MARKER],
  ["/zadania", "Zadania", ACTION_MARKER],
] as const;

const FAILURES: [string, CalendarReply][] = [
  ["403", problem(403, "not permitted")],
  ["500", problem(500, "internal error")],
  ["a network failure", "network-error"],
  ["an answer outside the contract", { status: 200, raw: '{"status":"access_lost_x"}' }],
];

const CASES = FAILURES.flatMap(([label, reply]) =>
  PAGES.map(([path, heading, marker]) => [label, path, heading, marker, reply] as const),
);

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

describe("K-04: a status read that fails shows nothing", () => {
  it.each(CASES)("with %s, %s renders with neither a notice nor an error", async (_label, path, heading, marker, reply) => {
    const app = openApp(path, reply);
    close = app.unmount;

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
    expect(await screen.findAllByText(marker, { exact: false })).not.toHaveLength(0);
    await waitFor(() => {
      expect(statusReads(app.calls)).toBeGreaterThan(0);
    });
    expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(window.location.pathname).toBe(path);
    expect(assign).not.toHaveBeenCalled();
  });

  it("contrast: the same page with the status 'access lost' shows the notice", async () => {
    const app = openApp("/klienci", linkState("access_lost"));
    close = app.unmount;

    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();
  });
});

describe("K-03: a session without `rep` sees no link UI and calls no link endpoint", () => {
  it.each(["/", "/klienci", "/zadania", "/kalendarz-google", "/google-link/callback?code=c-1&state=s-1"])(
    "a manager-only session on %s",
    async (href) => {
      const app = openApp(href, linkState("access_lost"), { roles: ["manager"] });
      close = app.unmount;

      await screen.findByRole("heading", { level: 1 });
      // Let any read the page would make leave first.
      await new Promise((settle) => setTimeout(settle, 50));
      expect(linkCalls(app.calls)).toEqual([]);
      expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
      expect(screen.queryByRole("link", { name: "Kalendarz Google" })).toBeNull();
      expect(screen.queryByRole("button", { name: /połącz|rozłącz/i })).toBeNull();
      expect(screen.queryByRole("alert")).toBeNull();
      expect(window.location.search).toBe("");
    },
  );

  it("contrast: a rep+manager session reads its own status and is offered the link screen", async () => {
    const app = openApp("/", linkState("access_lost"), { roles: ["rep", "manager"] });
    close = app.unmount;

    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();
    expect(statusReads(app.calls)).toBeGreaterThan(0);
    // EKO-1-42 C-1 A (C-2 A): offered as the navigation's item since the welcome panel went.
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
    expect(within(navigation).getByRole("link", { name: "Kalendarz Google" })).toBeVisible();
    expect(screen.getAllByRole("link", { name: "Kalendarz Google" })).toHaveLength(1);
  });
});
