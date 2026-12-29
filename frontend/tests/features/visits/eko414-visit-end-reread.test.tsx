import { act, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import {
  FARM,
  listed,
  ORCHARD,
  periodUrl,
  stubVisitApi,
  visit,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-14 (#275): My day left open past the end of a shown Planned visit reads the day again, so
// the server's Held shows and the next Planned visit takes the card, with no reload; before that
// end nothing is read again. Synthetic values only (ADR-0005).
inDeviceZone();

const TODAY = "2026-10-24";
const DAY = periodUrl(TODAY, TODAY);
const FIRST = visit("2026-10-24T08:00:00Z", "2026-10-24T09:00:00Z", "planned", FARM);
const SECOND = visit("2026-10-24T12:00:00Z", "2026-10-24T13:00:00Z", "planned", ORCHARD);
const MINUTE = 60_000;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// The server derives the state from its own clock, `lag` milliseconds behind the device's.
function openAt(instant: string, lag = 0, offline = { now: false }) {
  clockAt(instant);
  const derived = (one: Visit): Visit => ({
    ...one,
    state: Date.parse(one.ends_at) <= Date.now() - lag ? "held" : "planned",
  });
  const answer = (): Promise<VisitReply> =>
    Promise.resolve(
      offline.now
        ? { status: 503, body: { detail: "temporarily unavailable" } }
        : listed(derived(FIRST), derived(SECOND)),
    );
  const { calls } = stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: answer,
    [`GET ${DAY}`]: answer,
  });
  window.history.replaceState(null, "", "/moj-dzien");
  render(<App />);
  return { dayReads: () => calls.filter((call) => call.url === DAY).length };
}

async function cardOf(name: string): Promise<void> {
  await waitFor(() => {
    const card = screen.getByRole("article", { name: "Najbliższa wizyta" });
    expect(within(card).getByRole("heading", { name })).toBeVisible();
  });
}

async function pass(milliseconds: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(milliseconds);
  });
}

describe("#275: My day follows the end of a shown Planned visit", () => {
  it("past the end the visit shows as Odbyta and the later one is the next visit", async () => {
    openAt("2026-10-24T08:30:00Z");
    await cardOf(FARM.name);

    await pass(31 * MINUTE);

    await cardOf(ORCHARD.name);
    const agenda = screen.getByRole("list", { name: "Agenda dnia" });
    expect(within(agenda).getByRole("heading", { name: FARM.name })).toBeVisible();
    expect(within(agenda).getByText("Odbyta")).toBeVisible();
  });

  it("contrast: before the end nothing is read again, and after it exactly once", async () => {
    const { dayReads } = openAt("2026-10-24T08:30:00Z");
    await cardOf(FARM.name);

    await pass(29 * MINUTE);
    expect(dayReads()).toBe(1);

    await pass(30 * MINUTE);
    expect(dayReads()).toBe(2);
  });

  it("a failed re-read keeps the day on screen and is asked again a minute later", async () => {
    const offline = { now: false };
    openAt("2026-10-24T08:59:30Z", 0, offline);
    await cardOf(FARM.name);
    offline.now = true;

    await pass(40_000);
    await cardOf(FARM.name);
    expect(screen.queryByText("Nie udało się wczytać wizyt.")).not.toBeInTheDocument();

    offline.now = false;
    await pass(MINUTE);
    await cardOf(ORCHARD.name);
  });

  it("a server clock behind the device's is asked again a minute later, not in a loop", async () => {
    const { dayReads } = openAt("2026-10-24T08:59:00Z", 90_000);
    await cardOf(FARM.name);

    await pass(MINUTE + 1_000);
    expect(dayReads()).toBe(2);
    // In short steps, so an answer that asked again at once would show as one more read each.
    for (let step = 0; step < 5; step += 1) {
      await pass(1_000);
    }
    expect(dayReads()).toBe(2);
    await cardOf(FARM.name);

    await pass(2 * MINUTE);
    await cardOf(ORCHARD.name);
    expect(dayReads()).toBeLessThanOrEqual(4);
  });
});
