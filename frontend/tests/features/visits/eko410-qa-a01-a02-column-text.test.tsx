import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { action } from "../../support/actions-http";
import {
  FROZEN_NOW,
  pageData,
  REMINDERS_URL,
  session,
  stubCalendarApp,
  type CalendarReply,
} from "../../support/calendar-link-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 A-01 and A-02 (accepted at gate 2): My day's second column is headed "Sprawy do
// załatwienia" with the reminders' own intro, not P2's "Kolejne kroki po spotkaniu."; its list is
// named by the column's title while the Pulpit list keeps "Przypomnienia". Providers as in
// mount.tsx. Synthetic values only (ADR-0005).
inDeviceZone();

const COLUMN = "Sprawy do załatwienia";
const AREA = "Przypomnienia";
const REMINDERS_INTRO = "Twoje zadania z terminem na dziś i zaległe.";
const P2_INTRO = "Kolejne kroki po spotkaniu.";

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

const ENTRY = action({ description: "Syntetyczne zadanie", due_date: "2026-12-03" });

function answer(...items: Action[]): CalendarReply {
  return { status: 200, body: { count: items.length, items } };
}

function open(path: string) {
  stubCalendarApp({ ...pageData(), [`GET ${REMINDERS_URL}`]: answer(ENTRY) });
  clockAt(FROZEN_NOW);
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(["rep"])}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
}

describe("A-01: the column's heading and intro", () => {
  it("the column is headed 'Sprawy do załatwienia' and its intro is the reminders intro, not P2's", async () => {
    open("/moj-dzien");
    const column = await screen.findByRole("region", { name: COLUMN });

    expect(within(column).getByRole("heading", { level: 2, name: COLUMN })).toBeVisible();
    expect(within(column).getByText(REMINDERS_INTRO, { selector: "p" })).toBeVisible();
    expect(within(column).queryByText(P2_INTRO)).toBeNull();
  });
});

describe("A-02: the list's accessible name", () => {
  it("the column's list is named by the column's title, not 'Przypomnienia'", async () => {
    open("/moj-dzien");
    const column = await screen.findByRole("region", { name: COLUMN });
    const list = await within(column).findByRole("list", { name: COLUMN });

    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
    expect(within(column).queryByRole("list", { name: AREA })).toBeNull();
  });

  it("contrast: the Pulpit list holding the same entry keeps the name 'Przypomnienia'", async () => {
    open("/");
    const area = await screen.findByRole("region", { name: AREA });
    const list = await within(area).findByRole("list", { name: AREA });

    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
    expect(within(area).queryByRole("list", { name: COLUMN })).toBeNull();
  });
});
