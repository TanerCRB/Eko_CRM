import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { action } from "../../support/actions-http";
import { FROZEN_NOW, pageData, REMINDERS_URL, session, stubCalendarApp } from "../../support/calendar-link-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 K-05 / G-4 A, QA addition: the column shows no number of its own. The developer's
// check finds only a bare number or the word "Otwarte", so a labelled count ("Do zrobienia: 3",
// EKO-4-10-M36) went unseen. Here every text of the column outside its entries and its link is
// read: it holds no digit. Contrast: the entries themselves do carry digits (their due days), so
// the digit check is not blind. Synthetic values only (ADR-0005).
inDeviceZone();

const COLUMN = "Sprawy do załatwienia";
const ITEMS: Action[] = [
  action({ description: "Pierwsze", due_date: "2026-11-20", overdue: true }),
  action({ description: "Drugie", due_date: "2026-12-03" }),
  action({ description: "Trzecie", due_date: "2026-12-01" }),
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

// The column's own text: everything in it except its entries and its one link.
function ownText(region: HTMLElement): string {
  const copy = region.cloneNode(true) as HTMLElement;
  copy.querySelectorAll("article, a").forEach((element) => {
    element.remove();
  });
  return copy.textContent;
}

describe("K-05 (QA): G-4 A, the column carries no count of its own", () => {
  it("outside its entries and its link the column holds no digit, while its entries do", async () => {
    stubCalendarApp({
      ...pageData(),
      [`GET ${REMINDERS_URL}`]: { status: 200, body: { count: ITEMS.length, items: ITEMS } },
    });
    clockAt(FROZEN_NOW);
    window.history.replaceState(null, "", "/moj-dzien");
    render(
      <SessionContext value={session(["rep"])}>
        <RemindersProvider>
          <App />
        </RemindersProvider>
      </SessionContext>,
    );
    const region = await screen.findByRole("region", { name: COLUMN });
    const entries = await within(region).findAllByRole("article");

    expect(entries).toHaveLength(3);
    expect(ownText(region)).toContain("Sprawy do załatwienia");
    expect(ownText(region)).not.toMatch(/\d/);
    // Contrast: the same digit check sees the numbers the entries carry.
    expect(entries.map((entry) => /\d/.test(entry.textContent))).toEqual([true, true, true]);
  });
});
