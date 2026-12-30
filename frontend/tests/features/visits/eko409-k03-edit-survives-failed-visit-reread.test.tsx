import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import type { Visit } from "../../../src/api/visits";
import {
  cardTextOf,
  editText,
  fieldOf,
  ownNote,
  saveEdit,
  showApp,
  untilShown,
  VISIT_PATH,
  VISIT_URL,
} from "../../support/note-edits";
import {
  FARM_RECORD,
  noteList,
  noteUrl,
  sequence,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
  type ReplySource,
} from "../../support/notes-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-09 K-03: a visit change the server accepted has the visit read again; when that re-read
// fails (500, or no answer at all), the view says so and the notes section, with A's unsaved
// edit, stays where it was. A 404 still removes the section (gate-1 G-4 A). Device in New York,
// every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const TYPED = "Poprawka wpisana przed zmianą terminu.";
const READ_FAILED = "Nie udało się wczytać wizyty.";
const NOT_FOUND_TEXT = "Nie znaleziono tej wizyty.";

const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");
const moved: Visit = {
  ...visitOn("planned"),
  starts_at: "2026-11-21T09:00:00Z",
  ends_at: "2026-11-21T10:00:00Z",
  moved: true,
};

const SERVER_ERROR: NoteReply = { status: 500, body: { detail: "internal error" } };
const NO_ANSWER = (): Promise<NoteReply> => Promise.reject(new TypeError("Failed to fetch"));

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

// The visit view of a Planned visit listing A; the visit re-read after the change answers `reread`.
async function openWithA(reread: ReplySource, notes: NoteReply[] = [noteList(noteA)], edit?: Note) {
  clockAt("2026-11-20T08:00:00Z");
  let visitReads = 0;
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: () => {
      visitReads += 1;
      if (visitReads === 1) {
        return Promise.resolve<NoteReply>({ status: 200, body: visitOn("planned") });
      }
      return typeof reread === "function" ? reread() : Promise.resolve(reread);
    },
    [`GET ${NOTES}`]: sequence(...notes),
    [`PUT ${VISIT_URL}`]: { status: 200, body: moved },
    [`PUT ${noteUrl(noteA.id)}`]: { status: 200, body: edit ?? noteA },
  });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  showApp(VISIT_PATH);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  await screen.findByRole("list", { name: "Notatki" });
  return { ...stub, user };
}

async function moveVisit(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  const startDate = within(dialog).getByLabelText(/^Data rozpoczęcia/);
  await user.clear(startDate);
  await user.type(startDate, "2026-11-21");
  await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
}

function visitReadsAfterChange(calls: readonly { method: string; url: string }[]): number {
  const at = calls.findIndex((call) => call.method === "PUT" && call.url === VISIT_URL);
  return calls.slice(at + 1).filter((call) => call.method === "GET" && call.url === VISIT_URL).length;
}

describe("K-03: an unsaved edit survives a failed re-read of the visit", () => {
  it.each([
    ["HTTP 500", SERVER_ERROR],
    ["a network failure", NO_ANSWER],
  ] as const)("a re-read failing with %s shows the failure and keeps A's typed text", async (_, reread) => {
    const saved: Note = { ...noteA, text: TYPED };
    const { calls, user } = await openWithA(reread, [noteList(noteA), noteList(saved)], saved);
    await editText(user, noteA, TYPED);

    await moveVisit(user);

    expect(await screen.findByText(READ_FAILED)).toBeVisible();
    expect(visitReadsAfterChange(calls)).toBe(1);
    expect(fieldOf(noteA)).toHaveValue(TYPED);

    await saveEdit(user, noteA);
    await untilShown(noteA, TYPED);
    expect(calls.filter((call) => call.method === "PUT" && call.url === noteUrl(noteA.id))).toEqual([
      { method: "PUT", url: noteUrl(noteA.id), body: { text: TYPED } },
    ]);
  });

  it("contrast: A's edit saved before the change shows the server's text and no field after the failure", async () => {
    const saved: Note = { ...noteA, text: "Poprawka wpisana przed zmianą terminu" };
    const { user } = await openWithA(SERVER_ERROR, [noteList(noteA), noteList(saved)], saved);
    await editText(user, noteA, TYPED);
    await saveEdit(user, noteA);
    await untilShown(noteA, saved.text);

    await moveVisit(user);

    expect(await screen.findByText(READ_FAILED)).toBeVisible();
    expect(cardTextOf(noteA)).toBe(saved.text);
    expect(fieldOf(noteA)).toBeNull();
  });
});

describe("K-03 edges", () => {
  it("EKO-4-13: text typed in the add form survives the failed re-read too", async () => {
    const { user } = await openWithA(SERVER_ERROR);
    await user.click(screen.getByRole("textbox", { name: /^Nowa notatka/ }));
    await user.paste(TYPED);

    await moveVisit(user);

    expect(await screen.findByText(READ_FAILED)).toBeVisible();
    expect(screen.getByRole("textbox", { name: /^Nowa notatka/ })).toHaveValue(TYPED);
  });

  it("regression: a successful visit re-read keeps the edit", async () => {
    const { calls, user } = await openWithA({ status: 200, body: moved });
    await editText(user, noteA, TYPED);

    await moveVisit(user);

    await waitFor(() => {
      expect(visitReadsAfterChange(calls)).toBe(1);
    });
    await screen.findByText(/21 listopada 2026/);
    expect(fieldOf(noteA)).toHaveValue(TYPED);
  });

  it("a visit re-read answered 404 removes the notes and their edits, says not found, and sends no PUT", async () => {
    const { calls, user } = await openWithA({ status: 404, body: { detail: "not found" } });
    await editText(user, noteA, TYPED);

    await moveVisit(user);

    expect(await screen.findByText(NOT_FOUND_TEXT)).toBeVisible();
    expect(screen.queryByRole("heading", { level: 2, name: "Notatki" })).toBeNull();
    expect(screen.queryByDisplayValue(TYPED)).toBeNull();
    expect(calls.filter((call) => call.method === "PUT" && call.url === noteUrl(noteA.id))).toEqual([]);
  });
});
