import { screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { linkState, openApp } from "../../support/calendar-link-http";
import { declared, fraction, rulesFor, styleRules, tracks } from "../../support/cssom";
import { inDeviceZone } from "../../support/zone";

// EKO-4-10 K-01: My day lays the agenda and the second column side by side about 1.8:1, steps to
// 1.45:1 at 1200px and narrower (G-3 A) and stacks at 1000px and narrower (G-1 A), agenda first.
// jsdom evaluates no width media query, so the rules are read from the CSSOM; the rendered ratio
// at real widths is K-07. Page entry mounted, synthetic values only (ADR-0005).
inDeviceZone();

const AGENDA = "Dzisiejsze wizyty";
const COLUMN = "Sprawy do załatwienia";
const COLUMNS = "grid-template-columns";

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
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

async function openMyDay(roles: SessionInfo["roles"] = ["rep"]) {
  const app = openApp("/moj-dzien", linkState("linked"), { roles });
  close = app.unmount;
  await screen.findByRole("heading", { level: 1, name: "Mój dzień" });
  return app;
}

// The one element holding both columns as its direct children, so the grid places each in a track.
async function container(): Promise<HTMLElement> {
  const agenda = await screen.findByRole("region", { name: AGENDA });
  const column = await screen.findByRole("region", { name: COLUMN });
  const parent = agenda.parentElement;
  expect(parent).not.toBeNull();
  expect(column.parentElement).toBe(parent);
  return parent as HTMLElement;
}

function onlyRule(element: Element, media: string | null) {
  const found = rulesFor(element, COLUMNS, media);
  expect(found, `a rule for the container under ${String(media)}`).not.toHaveLength(0);
  const last = found[found.length - 1];
  if (last === undefined) throw new Error("no rule");
  return last;
}

describe("K-01: the CSSOM carrier is not empty", () => {
  it("finds the existing week strip's five-track grid, so an absent rule is a real absence", async () => {
    await openMyDay();
    const strip = screen.getByRole("group", { name: "Wybierz dzień" });

    expect(styleRules().length).toBeGreaterThan(0);
    const rule = onlyRule(strip, null);
    expect(declared(rule, COLUMNS)).toBe("repeat(5, 1fr)");
  });
});

describe("K-01: two columns, about 1.8:1, agenda first", () => {
  it("the agenda region and the second column sit in one container, the agenda first", async () => {
    await openMyDay();
    const grid = await container();
    const agenda = within(grid).getByRole("region", { name: AGENDA });
    const column = within(grid).getByRole("region", { name: COLUMN });

    expect(agenda.compareDocumentPosition(column) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(Array.from(grid.children).indexOf(agenda)).toBeLessThan(
      Array.from(grid.children).indexOf(column),
    );
  });

  it("a top-level rule gives the container two tracks, the first 1.8 times the second", async () => {
    await openMyDay();
    const grid = await container();
    const value = declared(onlyRule(grid, null), COLUMNS) ?? "";

    const split = tracks(value);
    expect(split).toHaveLength(2);
    expect(fraction(split[0] ?? "")).toBe(1.8);
    expect(fraction(split[1] ?? "")).toBe(1);
  });

  it("G-3 A: at 1200px and narrower the split is 1.45:1 with a 270px floor on the column", async () => {
    await openMyDay();
    const grid = await container();
    const value = declared(onlyRule(grid, "(max-width: 1200px)"), COLUMNS) ?? "";

    const split = tracks(value);
    expect(split).toHaveLength(2);
    expect(fraction(split[0] ?? "")).toBe(1.45);
    expect(split[1]).toBe("minmax(270px, 1fr)");
  });

  it("at 1000px and narrower (inclusive max-width) the container has one track", async () => {
    await openMyDay();
    const grid = await container();
    const value = declared(onlyRule(grid, "(max-width: 1000px)"), COLUMNS) ?? "";

    expect(tracks(value)).toHaveLength(1);
  });

  it("contrast: no 900px or 700px rule stands in for the stacking rule, and 1000px wins over 1200px", async () => {
    await openMyDay();
    const grid = await container();

    expect(rulesFor(grid, COLUMNS, "(max-width: 900px)")).toEqual([]);
    expect(rulesFor(grid, COLUMNS, "(max-width: 700px)")).toEqual([]);
    // Both conditions hold at 1000px and narrower, so the stacking rule must come later.
    expect(onlyRule(grid, "(max-width: 1000px)").order).toBeGreaterThan(
      onlyRule(grid, "(max-width: 1200px)").order,
    );
    expect(tracks(declared(onlyRule(grid, null), COLUMNS) ?? "")).toHaveLength(2);
  });

  it("G-5 A: an administrator-only session shows no column and the agenda keeps its content", async () => {
    await openMyDay(["administrator"]);
    const agenda = await screen.findByRole("region", { name: AGENDA });

    expect(screen.queryByRole("region", { name: COLUMN })).toBeNull();
    expect(within(agenda).getByRole("link", { name: "Pokaż tydzień" })).toBeVisible();
  });
});
