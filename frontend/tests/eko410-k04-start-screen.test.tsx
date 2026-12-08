import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { pageNavigation } from "../src/api/navigation";
import { linkState, openApp, REMINDERS_URL, type SentRequest } from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-4-10 K-04 (prohibition, C-1 A): opening "/" does not take the user to My day. "/" stays
// Pulpit with the reminders area and the sidebar as they are; the second column lives on
// /moj-dzien only. The page entry is mounted (session gate, providers), synthetic values only.
inDeviceZone();

const COLUMN = "Sprawy do załatwienia";
const ITEMS_WITH_CALENDAR = [
  "Pulpit",
  "Mój dzień",
  "Klienci",
  "Wizyty",
  "Zadania",
  "Kalendarz Google",
] as const;

let close: (() => void) | undefined;
let assign: MockInstance<(url: string) => void>;

beforeAll(async () => {
  await import("../src/features/Wizyty");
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

function remindersReads(calls: readonly SentRequest[]): number {
  return calls.filter((call) => call.method === "GET" && call.url === REMINDERS_URL).length;
}

async function settle() {
  await new Promise((done) => setTimeout(done, 120));
}

function currentItems(): string[] {
  const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation)
    .getAllByRole("link")
    .filter((link) => link.getAttribute("aria-current") === "page")
    .map(nameOf);
}

// The link's accessible name, without the count badge's text (EKO-1-42 G-1 A).
function nameOf(link: HTMLElement): string {
  return ITEMS_WITH_CALENDAR.find((name) => within(link.parentElement ?? link).queryByRole("link", { name }) === link) ?? "";
}

function open(path: string, roles: SessionInfo["roles"]) {
  const app = openApp(path, linkState("linked"), { roles });
  close = app.unmount;
  return app;
}

describe("K-04: / stays Pulpit and is not redirected to My day", () => {
  it.each([[["rep"]], [["manager"]], [["rep", "manager"]]] as const)(
    "a %j session lands on Pulpit with the reminders area, after every read settled",
    async (roles) => {
      window.history.replaceState(null, "", "/");
      const before = window.history.length;
      const pushState = vi.spyOn(window.history, "pushState");
      const { calls } = open("/", [...roles]);

      await screen.findByRole("region", { name: "Przypomnienia" });
      await waitFor(() => {
        expect(remindersReads(calls)).toBeGreaterThan(0);
      });
      await settle();

      expect(window.location.pathname).toBe("/");
      expect(window.history.length).toBe(before);
      expect(pushState).not.toHaveBeenCalled();
      expect(assign).not.toHaveBeenCalled();
      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Pulpit");
      expect(screen.getByRole("region", { name: "Przypomnienia" })).toBeVisible();
      expect(currentItems()).toEqual(["Pulpit"]);
      expect(screen.queryByRole("region", { name: COLUMN })).toBeNull();
      expect(screen.queryByRole("region", { name: "Dzisiejsze wizyty" })).toBeNull();
    },
  );

  it("G-5 A: an administrator-only session also stays on / with no column", async () => {
    window.history.replaceState(null, "", "/");
    const before = window.history.length;
    open("/", ["administrator"]);

    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await settle();

    expect(window.location.pathname).toBe("/");
    expect(window.history.length).toBe(before);
    expect(currentItems()).toEqual(["Pulpit"]);
    expect(screen.queryByRole("region", { name: COLUMN })).toBeNull();
  });

  it("the sidebar keeps its items in order", async () => {
    open("/", ["rep"]);
    await screen.findByRole("region", { name: "Przypomnienia" });
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });

    expect(within(navigation).getAllByRole("link").map(nameOf)).toEqual([...ITEMS_WITH_CALENDAR]);
  });
});

describe("K-04: contrast — /moj-dzien opened directly", () => {
  it("shows the heading Mój dzień, the second column and aria-current on Mój dzień", async () => {
    open("/moj-dzien", ["rep"]);

    expect(await screen.findByRole("heading", { level: 1, name: "Mój dzień" })).toBeVisible();
    expect(await screen.findByRole("region", { name: COLUMN })).toBeVisible();
    expect(currentItems()).toEqual(["Mój dzień"]);
    expect(screen.queryByRole("region", { name: "Przypomnienia" })).toBeNull();
  });
});
