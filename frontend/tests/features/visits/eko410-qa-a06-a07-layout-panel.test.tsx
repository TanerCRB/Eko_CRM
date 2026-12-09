import { screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { linkState, openApp } from "../../support/calendar-link-http";
import { declared, rulesFor } from "../../support/cssom";
import { inDeviceZone } from "../../support/zone";

// EKO-4-10 A-06 and A-07 (accepted at gate 2): with no second column (an administrator-only
// session, G-5 A) the wrapper around the agenda carries no two-column grid class, so the agenda
// takes the full width; the column is styled as P2's panel (12px radius, 22px padding, 17px
// heading) and the 1200px-and-narrower step uses P2's 20px gap. jsdom has no layout, so the rules
// are read from the CSSOM; the rendered widths are K-07. Page entry mounted, synthetic values
// only (ADR-0005).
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

async function openMyDay(roles: SessionInfo["roles"]): Promise<HTMLElement> {
  const app = openApp("/moj-dzien", linkState("linked"), { roles });
  close = app.unmount;
  await screen.findByRole("heading", { level: 1, name: "Mój dzień" });
  const agenda = await screen.findByRole("region", { name: AGENDA });
  const wrapper = agenda.parentElement;
  if (wrapper === null) throw new Error("the agenda has no wrapper");
  return wrapper;
}

// The value the last rule matching `element` under `media` declares for `property`.
function last(element: Element, property: string, media: string | null = null): string | null {
  const found = rulesFor(element, property, media);
  const rule = found[found.length - 1];
  return rule === undefined ? null : declared(rule, property);
}

describe("A-06: no column, no two-column grid", () => {
  it("an administrator-only session: the agenda's wrapper has no my-day-columns class and no grid rule matches it", async () => {
    const wrapper = await openMyDay(["administrator"]);

    expect(screen.queryByRole("region", { name: COLUMN })).toBeNull();
    expect(wrapper.classList.contains("my-day-columns")).toBe(false);
    expect(rulesFor(wrapper, COLUMNS, null)).toEqual([]);
    expect(rulesFor(wrapper, COLUMNS, "(max-width: 1200px)")).toEqual([]);
  });

  it("contrast: a rep session with the column: the same wrapper carries my-day-columns and a grid rule", async () => {
    const wrapper = await openMyDay(["rep"]);

    expect(within(wrapper).getByRole("region", { name: COLUMN })).toBeVisible();
    expect(wrapper.classList.contains("my-day-columns")).toBe(true);
    expect(rulesFor(wrapper, COLUMNS, null)).not.toEqual([]);
  });
});

describe("A-07: the column as P2's panel, and the 1200px gap", () => {
  it("the column's rule gives a 12px corner radius and 22px padding", async () => {
    await openMyDay(["rep"]);
    const column = await screen.findByRole("region", { name: COLUMN });

    expect(last(column, "border-radius")).toBe("12px");
    expect(last(column, "padding")).toBe("22px");
  });

  it("the column's heading is 17px", async () => {
    await openMyDay(["rep"]);
    const column = await screen.findByRole("region", { name: COLUMN });
    const heading = within(column).getByRole("heading", { level: 2, name: COLUMN });

    expect(last(heading, "font-size")).toBe("17px");
  });

  it("at 1200px and narrower the two columns' gap is 20px, against 26px at full width", async () => {
    const wrapper = await openMyDay(["rep"]);

    expect(last(wrapper, "gap", "(max-width: 1200px)")).toBe("20px");
    expect(last(wrapper, "gap")).toBe("26px");
  });
});
