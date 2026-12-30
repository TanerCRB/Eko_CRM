import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import type { Visit } from "../../../src/api/visits";
import {
  addNote,
  editText,
  fieldOf,
  ownNote,
  saveEdit,
  showApp,
  untilShown,
  VISIT_PATH,
  VISIT_URL,
  type User,
} from "../../support/note-edits";
import {
  FARM_RECORD,
  noteList,
  noteUrl,
  OTHER_VISIT_ID,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
  type RecordedCall,
} from "../../support/notes-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-09 K-06 (ADR-0005, PD-C3 free text): until Save, the text typed into a kept edit reaches no
// request, no location, no history state and no console call, whichever re-read keeps it (an add,
// a sibling save, a failed visit re-read); and it leaves with the screen, once the user confirmed leaving it (EKO-4-13). The storage half is the
// ADR-0005-C12 static check's. Device in New York, every answer stubbed, synthetic values only.
inDeviceZone();

const MARKER = "ZNACZNIK-7f3a-ąęś";
const NOTES = visitNotesUrl(VISIT_ID);
const OTHER_NOTES = visitNotesUrl(OTHER_VISIT_ID);
const CONSOLE = ["log", "info", "warn", "error", "debug", "trace"] as const;

const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");
const noteB = ownNote("Druga rozmowa o siewie.", "2026-11-21T10:30:00Z");
const savedB: Note = { ...noteB, text: "Poprawka do notatki B" };
const markedA: Note = { ...noteA, text: MARKER };
const moved: Visit = {
  ...visitOn("planned"),
  starts_at: "2026-11-21T09:00:00Z",
  ends_at: "2026-11-21T10:00:00Z",
  moved: true,
};

let consoleSpies: MockInstance[] = [];

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  consoleSpies = CONSOLE.map((method) => vi.spyOn(console, method));
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

type Trigger = "an add" | "a sibling save" | "a failed visit re-read";

function routesFor(trigger: Trigger) {
  let visitReads = 0;
  let notesReads = 0;
  let savedA = false;
  return {
    [`GET ${VISIT_URL}`]: () => {
      visitReads += 1;
      const failed = trigger === "a failed visit re-read" && visitReads === 2;
      return Promise.resolve<NoteReply>(
        failed
          ? { status: 500, body: { detail: "internal error" } }
          : { status: 200, body: visitOn("planned") },
      );
    },
    [`GET ${NOTES}`]: () => {
      notesReads += 1;
      const shownB = trigger === "a sibling save" && notesReads > 1 ? savedB : noteB;
      return Promise.resolve(noteList(shownB, savedA ? markedA : noteA));
    },
    [`POST ${NOTES}`]: { status: 201, body: noteB } satisfies NoteReply,
    [`PUT ${noteUrl(noteB.id)}`]: { status: 200, body: savedB } satisfies NoteReply,
    [`PUT ${noteUrl(noteA.id)}`]: () => {
      savedA = true;
      return Promise.resolve<NoteReply>({ status: 200, body: markedA });
    },
    [`PUT ${VISIT_URL}`]: { status: 200, body: moved } satisfies NoteReply,
    [`GET /api/visits/${OTHER_VISIT_ID}`]: {
      status: 200,
      body: visitOn("planned", OTHER_VISIT_ID),
    } satisfies NoteReply,
    [`GET ${OTHER_NOTES}`]: noteList(),
  };
}

async function pull(user: User, trigger: Trigger) {
  if (trigger === "an add") {
    await addNote(user, "Nowa notatka po rozmowie.");
    await untilShown(noteB, noteB.text);
    return;
  }
  if (trigger === "a sibling save") {
    await editText(user, noteB, "Poprawka do notatki B");
    await saveEdit(user, noteB);
    await untilShown(noteB, savedB.text);
    return;
  }
  await user.click(screen.getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  const startDate = within(dialog).getByLabelText(/^Data rozpoczęcia/);
  await user.clear(startDate);
  await user.type(startDate, "2026-11-21");
  await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
  await screen.findByText("Nie udało się wczytać wizyty.");
}

// A's edit holds the marker and the trigger's re-read has answered; nothing saved A yet.
async function markedThenPulled(trigger: Trigger) {
  clockAt("2026-11-20T08:00:00Z");
  const stub = stubNoteApi(routesFor(trigger));
  showApp(VISIT_PATH);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  await screen.findByRole("list", { name: "Notatki" });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  await editText(user, noteA, MARKER);
  await pull(user, trigger);
  expect(fieldOf(noteA)).toHaveValue(MARKER);
  return { ...stub, user };
}

function carrying(calls: readonly RecordedCall[]): RecordedCall[] {
  return calls.filter(
    (call) => call.url.includes(MARKER) || JSON.stringify(call.body ?? null).includes(MARKER),
  );
}

function consoleCallsWithMarker(): unknown[][] {
  return consoleSpies.flatMap((spy) =>
    spy.mock.calls.filter((args) =>
      args.some((arg) => String(arg).includes(MARKER) || JSON.stringify(arg ?? null).includes(MARKER)),
    ),
  );
}

function go(path: string) {
  act(() => {
    window.history.pushState(null, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
}

const TRIGGERS: Trigger[] = ["an add", "a sibling save", "a failed visit re-read"];

describe("K-06: before Save the typed text reaches no request, location, history state or console", () => {
  it.each(TRIGGERS)("after %s", async (trigger) => {
    const { calls } = await markedThenPulled(trigger);

    expect(carrying(calls)).toEqual([]);
    expect(window.location.href).not.toContain(MARKER);
    expect(window.location.href).not.toContain(encodeURIComponent(MARKER));
    expect(JSON.stringify(window.history.state ?? null)).not.toContain(MARKER);
    expect(consoleCallsWithMarker()).toEqual([]);
  });
});

describe("K-06 contrasts", () => {
  it.each(TRIGGERS)("after %s, Save sends exactly one request with the text: a PUT to A's id", async (trigger) => {
    const { calls, user } = await markedThenPulled(trigger);

    await saveEdit(user, noteA);
    await untilShown(noteA, MARKER);

    expect(carrying(calls)).toEqual([{ method: "PUT", url: noteUrl(noteA.id), body: { text: MARKER } }]);
  });

  it.each(TRIGGERS)("after %s, going to another visit and back shows A with no field", async (trigger) => {
    const { user } = await markedThenPulled(trigger);

    go(`/wizyty/${OTHER_VISIT_ID}`);
    // EKO-4-13: leaving asks first, and shows the visit still.
    expect(fieldOf(noteA)).toHaveValue(MARKER);
    await user.click(screen.getByRole("button", { name: "Odrzuć tekst i wyjdź" }));
    await vi.waitFor(() => {
      expect(window.location.pathname).toBe(`/wizyty/${OTHER_VISIT_ID}`);
    });
    await screen.findByRole("heading", { level: 2, name: "Notatki" });
    expect(screen.queryByDisplayValue(MARKER)).toBeNull();
    go(VISIT_PATH);
    await screen.findByRole("list", { name: "Notatki" });

    expect(fieldOf(noteA)).toBeNull();
    expect(screen.queryByDisplayValue(MARKER)).toBeNull();
  });
});
