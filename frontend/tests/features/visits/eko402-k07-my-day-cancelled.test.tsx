import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { FARM, listed, ORCHARD, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-02 K-07, G-5 A on My day: a Cancelled visit of today is never the next visit and is left
// out of the five-day strip count, while the day's agenda still lists it, marked Cancelled. Days
// come from warsaw.ts with the device in New York. Synthetic values only (ADR-0005).
inDeviceZone();

const TODAY = "2026-10-25";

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

// 00:30 Warsaw on 25 October (the 25-hour day) is still 24 October in New York.
const EARLY = visit("2026-10-24T22:30:00Z", "2026-10-24T23:30:00Z", "cancelled", ORCHARD);
const LATER = visit("2026-10-25T11:00:00Z", "2026-10-25T12:00:00Z", "planned", FARM);
const TUESDAY_CANCELLED = visit("2026-10-27T09:00:00Z", "2026-10-27T10:00:00Z", "cancelled", FARM);

function openMyDay(strip: Visit[], today: Visit[]) {
  clockAt("2026-10-24T22:00:00Z");
  stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-29")}`]: listed(...strip),
    [`GET ${periodUrl(TODAY, TODAY)}`]: listed(...today),
  });
  window.history.replaceState(null, "", "/moj-dzien");
  render(<App />);
}

async function counts() {
  const found = await screen.findAllByText(/^\d+ wizyt/);
  return found.map((count) => count.textContent);
}

describe("K-07 (G-5 A): a Cancelled visit on My day", () => {
  it("is not the next visit, though it is today's first; the later Planned one is", async () => {
    openMyDay([EARLY, LATER], [EARLY, LATER]);

    const next = await screen.findByRole("article", { name: "Najbliższa wizyta" });
    expect(within(next).getByRole("heading", { name: FARM.name })).toBeVisible();
    expect(within(next).queryByText(ORCHARD.name)).not.toBeInTheDocument();
  });

  it("is left out of the strip count, today and on another day", async () => {
    openMyDay([EARLY, LATER, TUESDAY_CANCELLED], [EARLY, LATER]);

    expect(await counts()).toEqual(["1 wizyta", "0 wizyt", "0 wizyt", "0 wizyt", "0 wizyt"]);
  });

  it("is still listed in the day's agenda, marked Cancelled, at its Warsaw time", async () => {
    openMyDay([EARLY, LATER], [EARLY, LATER]);

    const agenda = await screen.findByRole("list", { name: "Agenda dnia" });
    const rows = within(agenda).getAllByRole("listitem");
    expect(rows).toHaveLength(1);
    const cancelled = rows[0] as HTMLElement;
    expect(within(cancelled).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
    expect(within(cancelled).getByText("Odwołana")).toBeVisible();
    expect(within(cancelled).getByText("00:30 – 01:30")).toBeVisible();
  });

  it("a day holding only a Cancelled visit has no next visit, counts 0, and lists it", async () => {
    openMyDay([EARLY], [EARLY]);

    expect(await counts()).toEqual(["0 wizyt", "0 wizyt", "0 wizyt", "0 wizyt", "0 wizyt"]);
    const agenda = await screen.findByRole("list", { name: "Agenda dnia" });
    expect(within(agenda).getByText("Odwołana")).toBeVisible();
    expect(screen.queryByRole("article", { name: "Najbliższa wizyta" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Czas na rozmowę" })).not.toBeInTheDocument();
  });

  it("contrast: the same day with that visit Planned counts it and shows it as next", async () => {
    const planned: Visit = { ...EARLY, state: "planned" };
    openMyDay([planned, LATER, { ...TUESDAY_CANCELLED, state: "planned" }], [planned, LATER]);

    expect(await counts()).toEqual(["2 wizyty", "0 wizyt", "1 wizyta", "0 wizyt", "0 wizyt"]);
    const next = screen.getByRole("article", { name: "Najbliższa wizyta" });
    expect(within(next).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
  });
});
