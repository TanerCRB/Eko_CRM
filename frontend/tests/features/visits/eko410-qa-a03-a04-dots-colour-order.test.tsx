import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { declared, rulesFor } from "../../support/cssom";
import { FARM, listed, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 A-03 and A-04 (accepted at gate 2): the strip's dots take `--color-muted`, and
// `--color-leaf` on the selected day; they sit between the day label and the kept visit-count
// text inside the day button. jsdom has no layout or cascade, so the colour is read from the
// CSSOM rules that match the rendered dot; what the colour looks like is K-07. Synthetic values
// only (ADR-0005).
inDeviceZone();

const STRIP = periodUrl("2026-11-16", "2026-11-20");
const TODAY_READ = periodUrl("2026-11-16", "2026-11-16");
// One visit today (the selected day) and two on Wednesday (not selected).
const TODAY_VISIT = visit("2026-11-16T09:00:00Z", "2026-11-16T09:30:00Z", "planned", FARM);
const WEDNESDAY = [
  visit("2026-11-18T09:00:00Z", "2026-11-18T09:30:00Z", "planned", FARM),
  visit("2026-11-18T11:00:00Z", "2026-11-18T11:30:00Z", "planned", FARM),
];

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

async function openMyDay(): Promise<HTMLElement[]> {
  clockAt("2026-11-16T10:00:00Z");
  stubVisitApi({
    [`GET ${STRIP}`]: listed(TODAY_VISIT, ...WEDNESDAY),
    [`GET ${TODAY_READ}`]: listed(TODAY_VISIT),
  });
  window.history.replaceState(null, "", "/moj-dzien");
  render(
    <SessionContext value={{ subject: "synthetic-subject-0410", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  await screen.findAllByText(/^\d+ wizyt/);
  const strip = screen.getByRole("group", { name: "Wybierz dzień" });
  return within(strip).getAllByRole("button");
}

function firstDot(day: HTMLElement): HTMLElement {
  const dot = day.querySelector<HTMLElement>(".day-dot");
  if (dot === null) throw new Error("no dot in the day button");
  return dot;
}

// Top-level background values matching the dot, in document order; the later rule wins a tie and
// the selected-day rule is also the more specific one.
function backgrounds(dot: Element): string[] {
  return rulesFor(dot, "background", null).map((rule) => declared(rule, "background") ?? "");
}

describe("A-03: the dots' colour", () => {
  it("a dot on a day not selected is coloured only by var(--color-muted)", async () => {
    const days = await openMyDay();
    const wednesday = days[2];
    if (wednesday === undefined) throw new Error("no Wednesday");
    expect(wednesday).toHaveAttribute("aria-pressed", "false");

    expect(backgrounds(firstDot(wednesday))).toEqual(["var(--color-muted)"]);
  });

  it("contrast: a dot on the selected day ends on var(--color-leaf)", async () => {
    const days = await openMyDay();
    const today = days[0];
    if (today === undefined) throw new Error("no today");
    expect(today).toHaveAttribute("aria-pressed", "true");

    const values = backgrounds(firstDot(today));
    expect(values[values.length - 1]).toBe("var(--color-leaf)");
    expect(values).toContain("var(--color-muted)");
  });
});

describe("A-04: where the dots sit", () => {
  it("in each day button the dots come after the day label and before the visit-count text", async () => {
    const days = await openMyDay();

    for (const index of [0, 2]) {
      const day = days[index];
      if (day === undefined) throw new Error("no day");
      const children = Array.from(day.children);
      const label = children.findIndex((child) => child.querySelector("strong") !== null);
      const dots = children.findIndex((child) => child.classList.contains("day-dots"));
      const count = children.findIndex((child) => child.classList.contains("day-count"));

      expect(label).toBeGreaterThanOrEqual(0);
      expect(dots).toBe(label + 1);
      expect(count).toBe(dots + 1);
      expect(children[count]?.textContent).toMatch(/^\d+ wizyt/);
    }
  });
});
