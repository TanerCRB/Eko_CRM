import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  actionList,
  CUSTOMER_ID,
  NOT_FOUND,
  NOT_PERMITTED,
  note,
  NOTE_ID,
  noteActionsUrl,
  statusUrl,
  TRANSITION_REFUSED,
  VISIT_ID,
  visit,
} from "../../support/actions-http";
import { FARM_RECORD } from "../../support/notes-http";
import {
  readsOf,
  REMINDERS_URL,
  reminders,
  remindersReads,
  stubAppApi,
  type AppReply,
  type AppReplySource,
  type RecordedCall,
} from "../../support/reminders-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-05 K-07, QA: a refused status change made in a note's action list, on the customer view
// and on the visit view, reads the reminders no more than a refused change on Follow-ups does. The
// developer's refusal cases run on Follow-ups only, so a reminders re-read hooked to the note
// list's own refusal refresh (404, 409) went unnoticed. The contrast is the same click on the same
// card with the server accepting it: one element changes, the server's answer to the change.
// Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const SHOW = /^Pokaż zadania z notatki/;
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

async function openNoteList(path: string, due: Action, change: AppReply) {
  const stub = stubAppApi({
    ...noteRoutes(path),
    [`GET ${REMINDERS_URL}`]: reminders(due),
    [`GET ${noteActionsUrl(NOTE_ID)}`]: actionList(due),
    [`POST ${statusUrl(due.id)}`]: change,
  });
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  const user = userEvent.setup({ delay: null });
  if (path === CUSTOMER_PATH) {
    await user.click(await screen.findByRole("button", { name: "Pokaż notatki" }));
  }
  await user.click(await screen.findByRole("button", { name: SHOW }));
  await screen.findByRole("region", { name: "Zadania z notatki" });
  return { ...stub, user };
}

function noteReads(calls: readonly RecordedCall[]): number {
  return readsOf(calls, noteActionsUrl(NOTE_ID));
}

// Lets every answer already given reach the screen before a count is taken.
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 50));
}

describe.each([
  ["the customer view", CUSTOMER_PATH],
  ["the visit view", VISIT_PATH],
])("K-07, QA: a refused status change in a note's action list on %s", (_, path) => {
  it.each([
    ["403", NOT_PERMITTED, 1],
    ["404", NOT_FOUND, 2],
    ["the glossary's 409", TRANSITION_REFUSED, 2],
  ])("%s adds no reminders read; the note list's own refusal refresh stays", async (_, refusal, listReads) => {
    const due = action({ description: "Zaległe QA", due_date: "2026-11-20", overdue: true });
    const { calls, user } = await openNoteList(path, due, refusal);
    const card = await screen.findByRole("article", { name: "Zaległe QA" });
    await vi.waitFor(() => {
      expect(remindersReads(calls)).toBe(1);
    });

    await user.click(within(card).getByRole("button", { name: "Anulowane" }));

    await vi.waitFor(() => {
      expect(within(card).getByRole("alert")).toBeVisible();
    });
    await vi.waitFor(() => {
      expect(noteReads(calls)).toBe(listReads);
    });
    await settle();
    expect({ reminders: remindersReads(calls), list: noteReads(calls) }).toEqual({
      reminders: 1,
      list: listReads,
    });
  });

  it("contrast: the same change accepted adds exactly one reminders read", async () => {
    const due = action({ description: "Zaległe QA", due_date: "2026-11-20", overdue: true });
    const { calls, user } = await openNoteList(path, due, {
      status: 200,
      body: { ...due, status: "cancelled" },
    });
    const card = await screen.findByRole("article", { name: "Zaległe QA" });
    await vi.waitFor(() => {
      expect(remindersReads(calls)).toBe(1);
    });

    await user.click(within(card).getByRole("button", { name: "Anulowane" }));

    await vi.waitFor(() => {
      expect(remindersReads(calls)).toBe(2);
    });
    await settle();
    expect(remindersReads(calls)).toBe(2);
  });
});
