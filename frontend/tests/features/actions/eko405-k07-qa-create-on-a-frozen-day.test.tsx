import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  ACTIONS_URL,
  actionList,
  CUSTOMER_ID,
  note,
  NOTE_ID,
  noteActionsUrl,
  VISIT_ID,
  visit,
} from "../../support/actions-http";
import { FARM_RECORD } from "../../support/notes-http";
import {
  REMINDERS_URL,
  reminders,
  remindersReads,
  replies,
  stubAppApi,
  type AppReplySource,
} from "../../support/reminders-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-05 K-07, QA: an accepted create re-reads the reminders whatever its due day, so the SPA
// never judges due-ness (M8). The developer's create cases leave the device clock at the wall
// clock, so their "due tomorrow" day (2026-12-02) is tomorrow only before that date; on any later
// run it is already past on the device, and a re-read gated on "due day not after the device's
// today" passes them (it survived on 2026-12-03). Here the device clock is frozen on 2026-12-01
// (10:00 UTC, 05:00 in New York, 11:00 in Warsaw), so 2026-12-02 is tomorrow by every reckoning.
// The control is the same create due 2026-12-01, which reads under the mutant too: one element
// changes, the due day, and only the case the mutant gets wrong goes red.
// Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const SHOW = /^Pokaż zadania z notatki/;
const DESCRIPTION = /^Nowe zadanie/;
const DUE = /^Termin/;
const ADD = "Dodaj zadanie";
const CUSTOMER_PATH = `/klienci/${CUSTOMER_ID}`;
const VISIT_PATH = `/wizyty/${VISIT_ID}`;

beforeAll(async () => {
  await import("../../../src/features/Klienci");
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

function noteRoutes(path: string): Record<string, AppReplySource> {
  return path === CUSTOMER_PATH
    ? {
        [`GET /api/customers/${CUSTOMER_ID}`]: { status: 200, body: FARM_RECORD },
        [`GET /api/customers/${CUSTOMER_ID}/notes`]: { status: 200, body: { items: [note()] } },
      }
    : {
        [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visit() },
        [`GET /api/visits/${VISIT_ID}/notes`]: { status: 200, body: { items: [note()] } },
      };
}

async function createFromTheNoteList(path: string, day: string) {
  clockAt("2026-12-01T10:00:00Z");
  const first = action({ description: "Zaległe QA", due_date: "2026-11-20", overdue: true });
  const created = action({ description: "Nowe QA", due_date: day });
  const { calls } = stubAppApi({
    ...noteRoutes(path),
    [`GET ${REMINDERS_URL}`]: reminders(first),
    [`GET ${noteActionsUrl(NOTE_ID)}`]: replies(actionList(), actionList(created)),
    [`POST ${ACTIONS_URL}`]: { status: 201, body: created },
  });
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  const user = userEvent.setup({ delay: null, advanceTimers: vi.advanceTimersByTime });
  if (path === CUSTOMER_PATH) {
    await user.click(await screen.findByRole("button", { name: "Pokaż notatki" }));
  }
  await user.click(await screen.findByRole("button", { name: SHOW }));
  await screen.findByRole("region", { name: "Zadania z notatki" });
  await vi.waitFor(() => {
    expect(remindersReads(calls)).toBe(1);
  });
  // The frozen device clock is what makes the next due day "tomorrow" on the device as well.
  expect(new Date().toISOString().slice(0, 10)).toBe("2026-12-01");

  await user.type(screen.getByRole("textbox", { name: DESCRIPTION }), "Nowe QA");
  await user.type(screen.getByLabelText(DUE), day);
  await user.click(screen.getByRole("button", { name: ADD }));
  await screen.findByRole("article", { name: "Nowe QA" });
  await vi.waitFor(() => {
    expect(remindersReads(calls)).toBe(2);
  });
  await new Promise((resolve) => setTimeout(resolve, 50));
  return remindersReads(calls);
}

describe.each([
  ["the customer view", CUSTOMER_PATH],
  ["the visit view", VISIT_PATH],
])("K-07, QA: an accepted create in a note's action list on %s, device clock on 2026-12-01", (_, path) => {
  it("due tomorrow (2026-12-02) adds exactly one reminders read", async () => {
    expect(await createFromTheNoteList(path, "2026-12-02")).toBe(2);
  });

  it("control: due today (2026-12-01) adds exactly one reminders read, as it would under a due-gated re-read", async () => {
    expect(await createFromTheNoteList(path, "2026-12-01")).toBe(2);
  });
});
