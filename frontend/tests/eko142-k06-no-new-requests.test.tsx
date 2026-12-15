import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../src/api/navigation";
import { action, statusUrl } from "./support/actions-http";
import {
  ACTION_MARKER,
  ACTIONS_URL,
  LINK_URL,
  linkState,
  openApp,
  REMINDERS_URL,
  SESSION_URL,
  type SentRequest,
} from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 K-06 (prohibition): the completed shell adds no server request. Moving through every
// item and "Znajdź klienta" sends only what the destination screens send when opened by URL, never
// reads the reminders again (EKO-4-05 K-07), and reads the calendar-link status only on the
// navigations its provider already reads on (EKO-5-01). The page entry is mounted, so the
// providers sit where `mount.tsx` puts them.
inDeviceZone();

const ITEMS = ["Pulpit", "Mój dzień", "Klienci", "Wizyty", "Zadania", "Kalendarz Google"] as const;
const DESTINATIONS = ["/", "/moj-dzien", "/klienci", "/wizyty", "/zadania", "/kalendarz-google"] as const;
// Read by the providers above the route switch, not by a screen.
const AWAITING_DECISION_URL = "/api/visits/awaiting-decision";
const SESSION_LEVEL = [
  `GET ${SESSION_URL}`,
  `GET ${REMINDERS_URL}`,
  `GET ${LINK_URL}`,
  `GET ${AWAITING_DECISION_URL}`,
];

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../src/features/Klienci");
  await import("../src/features/Wizyty");
  await import("../src/features/Zadania");
  await import("../src/features/KalendarzGoogle");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function keyOf(call: SentRequest): string {
  return `${call.method} ${new URL(call.url, "http://localhost").pathname}`;
}

function countOf(calls: readonly SentRequest[], key: string): number {
  return calls.filter((call) => keyOf(call) === key).length;
}

async function settle() {
  await new Promise((done) => setTimeout(done, 120));
}

const due = action({ description: ACTION_MARKER, due_date: "2026-12-01", overdue: true });

function open(href: string) {
  const app = openApp(href, linkState("linked"), {
    routes: {
      [`GET ${ACTIONS_URL}`]: { status: 200, body: { items: [due] } },
      [`POST ${statusUrl(due.id)}`]: { status: 200, body: { ...due, status: "done" } },
    },
  });
  close = app.unmount;
  return app;
}

// What a screen sends when opened directly by URL, as "METHOD path" with the count of each.
async function directOpen(href: string): Promise<SentRequest[]> {
  const { calls } = open(href);
  await screen.findByRole("heading", { level: 1 });
  await settle();
  const sent = [...calls];
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  return sent;
}

function navigation(): HTMLElement {
  return screen.getByRole("navigation", { name: "Nawigacja główna" });
}

function trigger(): HTMLElement {
  return within(screen.getByRole("banner")).getByRole("button", { name: "Znajdź klienta" });
}

// Every item in order, "Znajdź klienta" twice, then back to Pulpit; returns the in-app navigations.
async function walk(user: ReturnType<typeof userEvent.setup>): Promise<number> {
  let navigations = 0;
  for (const [index, name] of ITEMS.entries()) {
    const before = window.location.pathname;
    await user.click(within(navigation()).getByRole("link", { name }));
    expect(window.location.pathname).toBe(DESTINATIONS[index]);
    navigations += before === window.location.pathname ? 0 : 1;
    await screen.findByRole("heading", { level: 1, name });
    await settle();
  }
  await user.click(trigger());
  navigations += 1;
  await screen.findByRole("heading", { level: 1, name: "Klienci" });
  await settle();
  await user.click(trigger());
  await settle();
  await user.click(within(navigation()).getByRole("link", { name: "Pulpit" }));
  navigations += 1;
  await screen.findByRole("heading", { level: 1, name: "Pulpit" });
  await settle();
  return navigations;
}

describe("K-06: the shell adds no request", () => {
  it("walking every item and the trigger sends only what the screens send opened by URL, and reads no reminders", { timeout: 30000 }, async () => {
    const direct = new Map<string, SentRequest[]>();
    for (const href of DESTINATIONS) {
      direct.set(href, await directOpen(href));
    }
    const signIn = direct.get("/") ?? [];
    const allowed = new Set([...direct.values()].flat().map(keyOf));

    const { calls } = open("/");
    const user = userEvent.setup({ delay: null });
    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await settle();
    expect(countOf(calls, `GET ${REMINDERS_URL}`)).toBe(countOf(signIn, `GET ${REMINDERS_URL}`));
    const navigations = await walk(user);

    expect(countOf(calls, `GET ${REMINDERS_URL}`)).toBe(countOf(signIn, `GET ${REMINDERS_URL}`));
    expect(countOf(calls, `GET ${SESSION_URL}`)).toBe(countOf(signIn, `GET ${SESSION_URL}`));
    expect(calls.map(keyOf).filter((key) => !allowed.has(key))).toEqual([]);
    // The status provider reads once per in-app navigation (EKO-5-01 K-04); the second trigger
    // activation, on /klienci, navigates nowhere and so reads nothing.
    expect(countOf(calls, `GET ${LINK_URL}`)).toBe(countOf(signIn, `GET ${LINK_URL}`) + navigations);
    // The decision provider reads once per in-app navigation too (EKO-5-04 K-01).
    expect(countOf(calls, `GET ${AWAITING_DECISION_URL}`)).toBe(
      countOf(signIn, `GET ${AWAITING_DECISION_URL}`) + navigations,
    );
    // Each screen's own reads equal those of its direct opens, one per arrival: /klienci is
    // reached twice (its item, then the trigger), the others once.
    const arrivals = ["/moj-dzien", "/klienci", "/wizyty", "/zadania", "/kalendarz-google", "/klienci"];
    const screenKeys = new Set(calls.map(keyOf).filter((key) => !SESSION_LEVEL.includes(key)));
    for (const key of screenKeys) {
      const expected = arrivals.reduce((sum, href) => sum + countOf(direct.get(href) ?? [], key), 0);
      expect([key, countOf(calls, key)]).toEqual([key, expected]);
    }
  });

  it("contrast: the same walk plus one accepted status change on /zadania reads the reminders once more", { timeout: 30000 }, async () => {
    const signIn = await directOpen("/");
    const { calls } = open("/");
    const user = userEvent.setup({ delay: null });
    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await settle();

    await walk(user);
    await user.click(within(navigation()).getByRole("link", { name: "Zadania" }));
    const card = await screen.findByRole("article", { name: ACTION_MARKER });
    await user.click(within(card).getByRole("button", { name: "Wykonane" }));
    await screen.findByText("Status zadania zmieniony.");
    await settle();

    expect(countOf(calls, `GET ${REMINDERS_URL}`)).toBe(countOf(signIn, `GET ${REMINDERS_URL}`) + 1);
  });
});
