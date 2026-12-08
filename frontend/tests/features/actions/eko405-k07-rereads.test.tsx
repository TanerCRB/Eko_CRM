import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  ACTIONS_URL,
  actionList,
  CUSTOMER_ID,
  NOT_FOUND,
  NOT_PERMITTED,
  note,
  NOTE_ID,
  noteActionsUrl,
  rejectedAt,
  statusUrl,
  TRANSITION_REFUSED,
  VISIT_ID,
  visit,
} from "../../support/actions-http";
import { FARM_RECORD } from "../../support/notes-http";
import {
  deferredReply,
  readsOf,
  REMINDERS_URL,
  reminders,
  remindersReads,
  replies,
  stubAppApi,
  type AppReply,
  type AppReplySource,
  type RecordedCall,
} from "../../support/reminders-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-05 K-07: the count and the list are read again at the Europe/Warsaw midnight and after
// every status change or create the server accepted in this SPA (Follow-ups and a note's action
// list, on the customer view and the visit view), and at no other time: no refusal, navigation,
// device-zone midnight or 60 s recheck reads them. Reminders reads are counted apart from every
// list's own reads. Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const AREA = "Przypomnienia";
const SHOW = /^Pokaż zadania z notatki/;
const DESCRIPTION = /^Nowe zadanie/;
const DUE = /^Termin/;
const ADD = "Dodaj zadanie";
const CUSTOMER_PATH = `/klienci/${CUSTOMER_ID}`;
const VISIT_PATH = `/wizyty/${VISIT_ID}`;
const CUSTOMER_NOTES_URL = `/api/customers/${CUSTOMER_ID}/notes`;

beforeAll(async () => {
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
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

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

function open(path: string, routes: Record<string, AppReplySource>) {
  const stub = stubAppApi(routes);
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(["rep"])}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  return stub;
}

function dashboardLink(): HTMLElement {
  const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation).getByRole("link", { name: "Pulpit" });
}

// The count sits on the Zadania item since EKO-1-42 (C-3 A); its number is read by text, not by
// a class.
function followUpsLink(): HTMLElement {
  const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation).getByRole("link", { name: "Zadania" });
}

function badge(): string | null {
  return within(followUpsLink()).queryByText(/^\d+$/)?.textContent ?? null;
}

async function badgeIs(expected: string | null) {
  await vi.waitFor(() => {
    expect(badge()).toBe(expected);
  });
}

async function shownOnLanding(): Promise<(string | null)[]> {
  const area = await screen.findByRole("region", { name: AREA });
  const list = await within(area).findByRole("list", { name: AREA });
  return within(list)
    .getAllByRole("article")
    .map((card) => card.querySelector("h3")?.textContent ?? null);
}

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

// Lets every answer already given reach the screen before a count is taken.
async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
}

function counts(calls: readonly RecordedCall[]) {
  return { reminders: remindersReads(calls), actions: readsOf(calls, ACTIONS_URL) };
}

describe("K-07: the Warsaw day change reads them again, the device's midnight does not", () => {
  it.each([
    ["winter, the year end", "2026-12-31T22:59:00Z", "2027-01-01T05:00:00Z"],
    ["summer", "2026-07-14T21:59:00Z", "2026-07-15T04:00:00Z"],
  ])("%s", async (_, mountedAt, newYorkMidnight) => {
    clockAt(mountedAt);
    const { calls } = open("/", {
      [`GET ${REMINDERS_URL}`]: replies(
        reminders(action({ description: "Wczorajsze" })),
        reminders(action({ description: "Wczorajsze" }), action({ description: "Dzisiejsze" })),
      ),
    });
    expect(await shownOnLanding()).toEqual(["Wczorajsze"]);
    expect(counts(calls)).toEqual({ reminders: 1, actions: 0 });

    await advance(59_000);
    await settle();
    expect(counts(calls)).toEqual({ reminders: 1, actions: 0 });

    await advance(2_000);
    await badgeIs("2");
    expect(await shownOnLanding()).toEqual(["Wczorajsze", "Dzisiejsze"]);
    expect(counts(calls)).toEqual({ reminders: 2, actions: 0 });

    // On to the New York midnight, then 3 hours of 60 s rechecks with nothing changing.
    await advance(Date.parse(newYorkMidnight) - Date.now() + 1_000);
    await settle();
    expect(counts(calls)).toEqual({ reminders: 2, actions: 0 });
    await advance(3 * HOUR);
    await settle();
    expect(counts(calls)).toEqual({ reminders: 2, actions: 0 });
    expect(badge()).toBe("2");
  });
});

function dueA(overrides: Partial<Action> = {}): Action {
  return action({ description: "Zaległe A", due_date: "2026-11-20", overdue: true, ...overrides });
}

describe("K-07: an accepted status change on Follow-ups reads them again, once", () => {
  it("a due action moved to Done adds one reminders read, and the badge shows the new count", async () => {
    const due = dueA();
    const other = action({ description: "Dzisiejsze B", due_date: "2026-12-01" });
    const { calls } = open("/zadania", {
      [`GET ${REMINDERS_URL}`]: replies(reminders(due, other), reminders(other)),
      [`GET ${ACTIONS_URL}`]: replies(actionList(due, other), actionList({ ...due, status: "done" }, other)),
      [`POST ${statusUrl(due.id)}`]: { status: 200, body: { ...due, status: "done" } },
    });
    const user = userEvent.setup({ delay: null });
    await badgeIs("2");
    const card = await screen.findByRole("article", { name: "Zaległe A" });
    expect(counts(calls)).toEqual({ reminders: 1, actions: 1 });

    await user.click(within(card).getByRole("button", { name: "Wykonane" }));

    await badgeIs("1");
    await settle();
    expect(counts(calls)).toEqual({ reminders: 2, actions: 2 });
  });
});

function noteRoutes(path: string): Record<string, AppReplySource> {
  return path === CUSTOMER_PATH
    ? {
        [`GET /api/customers/${CUSTOMER_ID}`]: { status: 200, body: FARM_RECORD },
        [`GET ${CUSTOMER_NOTES_URL}`]: { status: 200, body: { items: [note()] } },
      }
    : {
        [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visit() },
        [`GET /api/visits/${VISIT_ID}/notes`]: { status: 200, body: { items: [note()] } },
      };
}

async function openNoteList(path: string, routes: Record<string, AppReplySource>) {
  const stub = open(path, { ...noteRoutes(path), ...routes });
  const user = userEvent.setup({ delay: null });
  if (path === CUSTOMER_PATH) {
    // The customer view reads its notes only once asked for (EKO-4-03).
    await user.click(await screen.findByRole("button", { name: "Pokaż notatki" }));
  }
  await user.click(await screen.findByRole("button", { name: SHOW }));
  await screen.findByRole("region", { name: "Zadania z notatki" });
  return { ...stub, user };
}

function noteReads(calls: readonly RecordedCall[]): number {
  return readsOf(calls, noteActionsUrl(NOTE_ID));
}

describe.each([
  ["the customer view", CUSTOMER_PATH],
  ["the visit view", VISIT_PATH],
])("K-07: a note's action list on %s", (_, path) => {
  it("an accepted change of a due action to Cancelled adds one reminders read, and the badge updates", async () => {
    const due = dueA();
    const other = action({ description: "Dzisiejsze B", due_date: "2026-12-01" });
    const { calls, user } = await openNoteList(path, {
      [`GET ${REMINDERS_URL}`]: replies(reminders(due, other), reminders(other)),
      [`GET ${noteActionsUrl(NOTE_ID)}`]: replies(
        actionList(due, other),
        actionList({ ...due, status: "cancelled" }, other),
      ),
      [`POST ${statusUrl(due.id)}`]: { status: 200, body: { ...due, status: "cancelled" } },
    });
    await badgeIs("2");
    const card = await screen.findByRole("article", { name: "Zaległe A" });
    expect(remindersReads(calls)).toBe(1);

    await user.click(within(card).getByRole("button", { name: "Anulowane" }));

    await badgeIs("1");
    await settle();
    expect(remindersReads(calls)).toBe(2);
    expect(noteReads(calls)).toBe(2);
    expect(readsOf(calls, ACTIONS_URL)).toBe(0);
  });

  it.each([
    ["due today", "2026-12-01", 3],
    ["due on a past day", "2026-11-02", 3],
    ["due tomorrow, which the server leaves out", "2026-12-02", 2],
  ])("an accepted create %s adds one reminders read; the badge is the server's", async (_, day, after) => {
    const first = dueA();
    const second = action({ description: "Dzisiejsze B", due_date: "2026-12-01" });
    const created = action({ description: "Nowe C", due_date: day });
    const answerAfter: AppReply =
      after === 3 ? reminders(first, second, created) : reminders(first, second);
    const { calls, user } = await openNoteList(path, {
      [`GET ${REMINDERS_URL}`]: replies(reminders(first, second), answerAfter),
      [`GET ${noteActionsUrl(NOTE_ID)}`]: replies(actionList(), actionList(created)),
      [`POST ${ACTIONS_URL}`]: { status: 201, body: created },
    });
    await badgeIs("2");
    expect(remindersReads(calls)).toBe(1);

    await user.type(screen.getByRole("textbox", { name: DESCRIPTION }), "Nowe C");
    await user.type(screen.getByLabelText(DUE), day);
    await user.click(screen.getByRole("button", { name: ADD }));

    await screen.findByRole("article", { name: "Nowe C" });
    await vi.waitFor(() => {
      expect(remindersReads(calls)).toBe(2);
    });
    await badgeIs(String(after));
    await settle();
    expect(remindersReads(calls)).toBe(2);
  });

  it("contrast: the same form's create refused with 422 on a blank description adds none", async () => {
    const first = dueA();
    const { calls, user } = await openNoteList(path, {
      [`GET ${REMINDERS_URL}`]: reminders(first),
      [`GET ${noteActionsUrl(NOTE_ID)}`]: actionList(),
      [`POST ${ACTIONS_URL}`]: rejectedAt("description"),
    });
    await badgeIs("1");

    await user.type(screen.getByLabelText(DUE), "2026-12-01");
    await user.click(screen.getByRole("button", { name: ADD }));

    expect(await screen.findByText("Wpisz opis zadania, najwyżej 1000 znaków.")).toBeVisible();
    await settle();
    expect(remindersReads(calls)).toBe(1);
    expect(badge()).toBe("1");
  });
});

describe("K-07: a refused status change reads nothing new; the screen's own refusal handling stays", () => {
  it.each([
    ["403", NOT_PERMITTED, 1],
    ["404", NOT_FOUND, 2],
    ["the glossary's 409", TRANSITION_REFUSED, 2],
  ])("on Follow-ups, %s adds no reminders read", async (_, refusal, listReads) => {
    const due = dueA();
    const { calls } = open("/zadania", {
      [`GET ${REMINDERS_URL}`]: reminders(due),
      [`GET ${ACTIONS_URL}`]: actionList(due),
      [`POST ${statusUrl(due.id)}`]: refusal,
    });
    const user = userEvent.setup({ delay: null });
    await badgeIs("1");
    const card = await screen.findByRole("article", { name: "Zaległe A" });

    await user.click(within(card).getByRole("button", { name: "Wykonane" }));

    await vi.waitFor(() => {
      expect(within(card).getByRole("alert")).toBeVisible();
    });
    await vi.waitFor(() => {
      expect(readsOf(calls, ACTIONS_URL)).toBe(listReads);
    });
    await settle();
    // 404 and 409 still refresh the list itself, as GET /api/actions, as before (EKO-4-04 R-01).
    expect(counts(calls)).toEqual({ reminders: 1, actions: listReads });
  });
});

describe("K-07: navigation reads nothing new", () => {
  it("/ → /zadania → / → /klienci → / through the SPA's links: no reminders read, badge throughout", async () => {
    const { calls } = open("/", {
      [`GET ${REMINDERS_URL}`]: reminders(dueA({ description: "Ostatnia odpowiedź" })),
      [`GET ${ACTIONS_URL}`]: actionList(),
    });
    const user = userEvent.setup({ delay: null });
    expect(await shownOnLanding()).toEqual(["Ostatnia odpowiedź"]);
    const navigation = () => screen.getByRole("navigation", { name: "Nawigacja główna" });

    await user.click(followUpsLink());
    expect(await screen.findByRole("heading", { level: 1, name: "Zadania" })).toBeVisible();
    expect(badge()).toBe("1");
    await user.click(dashboardLink());
    expect(await shownOnLanding()).toEqual(["Ostatnia odpowiedź"]);
    await user.click(within(navigation()).getByRole("link", { name: "Klienci" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Klienci" })).toBeVisible();
    expect(badge()).toBe("1");
    await user.click(dashboardLink());

    expect(await shownOnLanding()).toEqual(["Ostatnia odpowiedź"]);
    expect(badge()).toBe("1");
    await settle();
    expect(remindersReads(calls)).toBe(1);
  });
});

describe("K-07: overlapping reads", () => {
  it("a read started after a change that resolves first is the one shown, not the older one", async () => {
    const due = dueA();
    const older = deferredReply();
    const newer = deferredReply();
    const pending = [older, newer];
    const { calls } = open("/zadania", {
      [`GET ${REMINDERS_URL}`]: () => pending.shift()?.promise ?? Promise.reject(new Error("extra")),
      [`GET ${ACTIONS_URL}`]: actionList(due),
      [`POST ${statusUrl(due.id)}`]: { status: 200, body: { ...due, status: "done" } },
    });
    const user = userEvent.setup({ delay: null });
    const card = await screen.findByRole("article", { name: "Zaległe A" });

    await user.click(within(card).getByRole("button", { name: "Wykonane" }));
    await vi.waitFor(() => {
      expect(remindersReads(calls)).toBe(2);
    });
    newer.resolve(reminders(action({ description: "Nowsza" })));
    await badgeIs("1");
    older.resolve(reminders(action(), action(), action()));
    await settle();

    expect(badge()).toBe("1");
  });
});
