import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import { navigateTo } from "../../../src/routing/location";
import { type CalendarSource, VISITS_PERIOD_URL } from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  DECISION_BADGE,
  openPrompted,
  POSTPONE,
  PROMPT,
  promptReadSettled,
  RESCHEDULE,
  visitView,
} from "../../support/decision-http";
import { FARM, ORCHARD, visit } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04 K-01 (VIS-11; gate 1 G-3 A, G-4 A, G-6 b A): while the server's prompt read reports an
// own Awaiting-decision visit, a rep session shows one prompt in the shell on every page, naming
// the customer and the Europe/Warsaw start, with reschedule, cancel for good and a postpone
// control. The same answer holding the visit in any other state shows no prompt, and the
// EKO-5-03 "decision" badge still shows where it did. The device is in New York.
inDeviceZone();

const V = visit("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z", "awaiting_decision", ORCHARD);
// What the Wizyty week (period read) lists: an Awaiting-decision visit carrying the badge.
const LISTED = visit("2026-12-04T11:00:00Z", "2026-12-04T12:00:00Z", "awaiting_decision", FARM);

const PAGES = [
  ["/", "Pulpit"],
  ["/moj-dzien", "Mój dzień"],
  ["/klienci", "Klienci"],
  ["/wizyty", "Wizyty"],
  ["/zadania", "Zadania"],
  ["/kalendarz-google", "Kalendarz Google"],
  [`/wizyty/${V.id}`, ORCHARD.name],
] as const;

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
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

function open(href: string, prompt: CalendarSource) {
  const app = openPrompted(href, prompt, {
    routes: {
      ...visitView(V),
      [`GET ${VISITS_PERIOD_URL}`]: { status: 200, body: { items: [LISTED] } },
    },
  });
  close = app.unmount;
  return app;
}

async function promptRegion(): Promise<HTMLElement> {
  return screen.findByRole("region", { name: PROMPT });
}

function go(href: string) {
  act(() => {
    navigateTo(href);
  });
}

describe("K-01: the owner is prompted on every page", () => {
  it.each(PAGES)("on %s the prompt shows in the shell, naming the customer and the Warsaw start", async (path, heading) => {
    open(path, awaiting(V));

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
    const prompt = await promptRegion();
    expect(within(screen.getByRole("main")).queryByRole("region", { name: PROMPT })).toBeNull();
    expect(within(prompt).getByText(ORCHARD.name)).toBeVisible();
    // 09:00 UTC on 2 Dec is 10:00 in Warsaw (CET) and 04:00 on the New York device.
    expect(within(prompt).getByText("2 grudnia 2026, 10:00")).toBeVisible();
    expect(within(prompt).getByRole("button", { name: RESCHEDULE })).toBeEnabled();
    expect(within(prompt).getByRole("button", { name: CANCEL_FOR_GOOD })).toBeEnabled();
    expect(within(prompt).getByRole("button", { name: POSTPONE })).toBeEnabled();
  });

  it("stays on every page while navigating between them", async () => {
    open("/", awaiting(V));
    await promptRegion();

    for (const [path, heading] of [...PAGES.slice(1), PAGES[0]]) {
      go(path);
      expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
      expect(within(await promptRegion()).getByText(ORCHARD.name)).toBeVisible();
    }
  });

  it("no Awaiting-decision visit: no prompt", async () => {
    const app = open("/", awaiting());

    expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    await promptReadSettled(app.calls);
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
  });
});

describe("K-01 contrast: the same visit in another state is not prompted", () => {
  it.each(["planned", "held", "cancelled"] as const)("%s: no prompt on any page, the badge still shows", async (state) => {
    const app = open("/", awaiting({ ...V, state }));

    for (const [index, [path, heading]] of PAGES.entries()) {
      if (index > 0) {
        go(path);
      }
      expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
      await promptReadSettled(app.calls, index + 1);
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
      if (path === "/wizyty") {
        const board = await screen.findByRole("region", { name: "Wizyty w tygodniu" });
        expect(await within(board).findByText(DECISION_BADGE)).toBeVisible();
      }
    }
  });

  it("the Wizyty badge shows alongside the prompt too", async () => {
    open("/wizyty", awaiting(V));

    await promptRegion();
    const board = await screen.findByRole("region", { name: "Wizyty w tygodniu" });
    expect(await within(board).findByText(DECISION_BADGE)).toBeVisible();
  });
});

describe("K-01 edges: several visits, one prompt at a time", () => {
  const EARLY = visit("2026-12-01T08:00:00Z", "2026-12-01T09:00:00Z", "awaiting_decision", FARM);
  const TIE = visit("2026-12-01T08:00:00Z", "2026-12-01T09:30:00Z", "awaiting_decision", {
    ...ORCHARD,
    id: "6a7b8c9d-0000-4000-8000-000000050401",
    name: "Pasieka Remis",
  });

  it("shows only the earliest start, whatever order the answer holds", async () => {
    open("/", awaiting(V, EARLY));

    const prompt = await promptRegion();
    expect(within(prompt).getByText(FARM.name)).toBeVisible();
    expect(within(prompt).queryByText(ORCHARD.name)).toBeNull();
    expect(screen.getAllByRole("region", { name: PROMPT })).toHaveLength(1);
  });

  it("ties keep the server's order", async () => {
    open("/", awaiting(TIE, EARLY, V));

    const prompt = await promptRegion();
    expect(within(prompt).getByText("Pasieka Remis")).toBeVisible();
  });

  it("a visit that enters Awaiting decision while in the app is prompted on the next page", async () => {
    // The server reports V only from the moment it enters Awaiting decision.
    let entered = false;
    const app = open("/", () => Promise.resolve(entered ? awaiting(V) : awaiting()));

    await promptReadSettled(app.calls);
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    entered = true;
    go("/klienci");
    expect(within(await promptRegion()).getByText(ORCHARD.name)).toBeVisible();
  });
});

describe("K-01 edges: the Warsaw calendar", () => {
  it.each([
    ["New Year's Eve 23:30 UTC is 1 January 00:30 in Warsaw", "2026-12-31T23:30:00Z", "1 stycznia 2027, 00:30"],
    ["the Saturday before Warsaw's change to summer time is still CET", "2027-03-27T08:00:00Z", "27 marca 2027, 09:00"],
    ["the Monday after it is CEST", "2027-03-29T08:00:00Z", "29 marca 2027, 10:00"],
  ])("%s", async (_name, startsAt, shown) => {
    const late = { ...V, starts_at: startsAt, ends_at: startsAt };
    open("/", awaiting(late));

    expect(within(await promptRegion()).getByText(shown)).toBeVisible();
  });
});

describe("K-01 edges: the customer name is text", () => {
  const LONG = `Gospodarstwo ${"Ł".repeat(287)}`;

  it.each([
    ["markup", "<script>alert(1)</script><b>Sad</b>"],
    ["diacritics", "Łąka Żółć"],
    ["300 characters", LONG],
  ])("%s is shown whole, as text", async (_name, name) => {
    open("/", awaiting({ ...V, customer: { ...ORCHARD, name } }));

    const prompt = await promptRegion();
    expect(within(prompt).getByText(name)).toBeVisible();
    expect(prompt.querySelector("script, b")).toBeNull();
  });

  it("a withheld customer is named by the fixed label", async () => {
    open("/", awaiting({ ...V, customer: { ...ORCHARD, name: null } }));

    expect(within(await promptRegion()).getByText("Dane klienta niedostępne")).toBeVisible();
  });
});

// A visit is only prompted once its answer passes the contracts layer.
describe("K-01: an answer outside the contract prompts nothing", () => {
  it("an unknown state", async () => {
    const app = open("/", { status: 200, raw: JSON.stringify({ items: [{ ...V, state: "decision" }] }) });

    expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    await promptReadSettled(app.calls);
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
  });
});
