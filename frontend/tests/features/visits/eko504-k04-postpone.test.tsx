import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { DecisionProvider } from "../../../src/features/visits/DecisionProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { navigateTo } from "../../../src/routing/location";
import { type CalendarSource, session } from "../../support/calendar-link-http";
import {
  awaiting,
  openPrompted,
  POSTPONE,
  PROMPT,
  promptReads,
  promptReadSettled,
  writes,
} from "../../support/decision-http";
import { FARM, ORCHARD, visit } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04 K-04 (SPA; gate 1 G-1 A, G-6 a B, Q-A5 A): postponing closes the prompt and sends no
// write; the postponed visit is not prompted again while the page lives, through every in-app
// navigation, while another visit not postponed still is. The postponement lives in page memory
// only (ADR-0005-C12): a reload, a new tab and a logout followed by a new login each prompt it
// again, and nothing reaches browser storage, the URL or the history. The device is in New York.
inDeviceZone();

const V = visit("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z", "awaiting_decision", ORCHARD);
const LATER = visit("2026-12-02T13:00:00Z", "2026-12-02T14:00:00Z", "awaiting_decision", FARM);
const NEWCOMER = visit("2026-12-03T08:00:00Z", "2026-12-03T09:00:00Z", "awaiting_decision", {
  ...FARM,
  id: "6a7b8c9d-0000-4000-8000-000000050402",
  name: "Ferma Nowa Decyzja",
});

const PAGES = [
  ["/moj-dzien", "Mój dzień"],
  ["/klienci", "Klienci"],
  ["/wizyty", "Wizyty"],
  ["/zadania", "Zadania"],
  ["/kalendarz-google", "Kalendarz Google"],
  ["/", "Pulpit"],
] as const;

let closers: (() => void)[] = [];
let setItem: MockInstance<Storage["setItem"]>;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  setItem = vi.spyOn(Storage.prototype, "setItem");
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  for (const close of closers) {
    close();
  }
  closers = [];
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(href: string, prompt: CalendarSource = awaiting(V)) {
  const app = openPrompted(href, prompt, {
    routes: { "POST /api/auth/logout": { status: 200, raw: JSON.stringify({ status: "logged_out" }) } },
  });
  closers.push(app.unmount);
  return app;
}

function reopen(href: string, prompt: CalendarSource = awaiting(V)) {
  const close = closers.pop();
  close?.();
  document.body.innerHTML = "";
  return open(href, prompt);
}

async function postpone(user: ReturnType<typeof userEvent.setup>, name: string) {
  const prompt = await screen.findByRole("region", { name: PROMPT });
  expect(within(prompt).getByText(name)).toBeVisible();
  await user.click(within(prompt).getByRole("button", { name: POSTPONE }));
}

function setupUser() {
  return userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
}

function go(href: string) {
  act(() => {
    navigateTo(href);
  });
}

function nothingStored() {
  expect(setItem).not.toHaveBeenCalled();
  expect(window.localStorage.length).toBe(0);
  expect(window.sessionStorage.length).toBe(0);
  expect(document.cookie).toBe("");
}

describe("K-04: postponing writes nothing and holds for the page", () => {
  it("closes the prompt and sends no POST, PUT, PATCH or DELETE", async () => {
    const app = open("/");
    const user = setupUser();
    const before = { href: window.location.href, length: window.history.length };

    await postpone(user, ORCHARD.name);

    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    expect(writes(app.calls)).toEqual([]);
    expect(window.location.href).toBe(before.href);
    expect(window.history.length).toBe(before.length);
    nothingStored();
  });

  it("no page of the same page session prompts it again, though the server still reports it", async () => {
    const app = open("/");
    const user = setupUser();
    await postpone(user, ORCHARD.name);
    const reads = promptReads(app.calls);

    for (const [index, [path, heading]] of PAGES.entries()) {
      go(path);
      expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
      await promptReadSettled(app.calls, reads + index + 1);
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    }
    expect(writes(app.calls)).toEqual([]);
    nothingStored();
    for (const call of app.calls) {
      expect(call.addressBar).not.toContain(encodeURIComponent(ORCHARD.name));
      expect(decodeURIComponent(call.addressBar)).not.toContain(ORCHARD.name);
    }
  });

  it("contrast: a second visit not postponed is still prompted in the same session", async () => {
    open("/", awaiting(V, LATER));
    const user = setupUser();

    await postpone(user, ORCHARD.name);

    const prompt = await screen.findByRole("region", { name: PROMPT });
    expect(within(prompt).getByText(FARM.name)).toBeVisible();
    go("/klienci");
    expect(await screen.findByRole("heading", { level: 1, name: "Klienci" })).toBeVisible();
    expect(within(await screen.findByRole("region", { name: PROMPT })).getByText(FARM.name)).toBeVisible();
    expect(screen.queryByText(ORCHARD.name)).toBeNull();
  });

  it("a visit that enters Awaiting decision after the postponement is prompted", async () => {
    let entered = false;
    open("/", () => Promise.resolve(entered ? awaiting(V, NEWCOMER) : awaiting(V)));
    const user = setupUser();
    await postpone(user, ORCHARD.name);

    entered = true;
    go("/zadania");

    const prompt = await screen.findByRole("region", { name: PROMPT });
    expect(within(prompt).getByText("Ferma Nowa Decyzja")).toBeVisible();
  });
});

describe("K-04: the postponement ends with the page", () => {
  it("a reload prompts it again", async () => {
    open("/wizyty");
    const user = setupUser();
    await postpone(user, ORCHARD.name);
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();

    reopen("/wizyty");

    expect(within(await screen.findByRole("region", { name: PROMPT })).getByText(ORCHARD.name)).toBeVisible();
    nothingStored();
  });

  it("a new tab prompts it, while the tab that postponed it still does not", async () => {
    const first = open("/");
    const user = setupUser();
    await postpone(user, ORCHARD.name);
    await promptReadSettled(first.calls);

    const tab = document.createElement("div");
    document.body.append(tab);
    const second = render(
      <SessionContext value={session(["rep"])}>
        <DecisionProvider>
          <App />
        </DecisionProvider>
      </SessionContext>,
      { container: tab },
    );
    closers.push(second.unmount);

    expect(within(await within(tab).findByRole("region", { name: PROMPT })).getByText(ORCHARD.name)).toBeVisible();
    const firstRoot = document.getElementById("root");
    if (firstRoot === null) {
      throw new Error("the first tab is gone");
    }
    expect(within(firstRoot).queryByRole("region", { name: PROMPT })).toBeNull();
    nothingStored();
  });

  it("a logout followed by a new login prompts it again", async () => {
    const app = open("/");
    const user = setupUser();
    await postpone(user, ORCHARD.name);
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Wyloguj się" }));
    await waitFor(() => {
      expect(app.calls.some((call) => call.method === "POST" && call.url === "/api/auth/logout")).toBe(true);
    });
    expect(writes(app.calls).map((call) => call.url)).toEqual(["/api/auth/logout"]);

    // The logout ends in a full page load; the new login starts a new page.
    reopen("/");

    expect(within(await screen.findByRole("region", { name: PROMPT })).getByText(ORCHARD.name)).toBeVisible();
    nothingStored();
  });
});
