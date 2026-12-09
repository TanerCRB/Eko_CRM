import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import {
  addNote,
  cancelEdit,
  cardTextOf,
  editText,
  fieldOf,
  openVisitView,
  ownNote,
  saveEdit,
  settle,
  untilShown,
  VISIT_URL,
  writes,
} from "../../support/note-edits";
import {
  noteList,
  noteUrl,
  sequence,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 K-04 (gate-1 G-1 A): when the re-read brings a different text for the note being edited,
// the open field keeps what the user typed; Save sends it (the last committed edit wins, no conflict
// detection), and Cancel shows the server's newest text. Device in New York, every answer stubbed,
// synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const S0 = "Treść zapisana na początku.";
const S1 = "Treść zmieniona w innej sesji.";
const T = "Treść wpisana teraz.";
const ADDED = "Nowa notatka po rozmowie.";

const noteA = ownNote(S0, "2026-11-20T09:15:00Z");
const changedA: Note = { ...noteA, text: S1 };
const noteB = ownNote(ADDED, "2026-11-21T10:30:00Z");

beforeAll(async () => {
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

// A listed with S0, typed T, then a note added and A re-read with S1.
async function typedThenChangedOnServer() {
  const savedA: Note = { ...noteA, text: T };
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(noteList(noteA), noteList(noteB, changedA), noteList(noteB, savedA)),
    [`POST ${NOTES}`]: { status: 201, body: noteB },
    [`PUT ${noteUrl(noteA.id)}`]: { status: 200, body: savedA },
  });
  const user = await openVisitView();
  await editText(user, noteA, T);
  await addNote(user, ADDED);
  await untilShown(noteB, ADDED);
  return { ...stub, user };
}

describe("K-04: a note changed on the server meanwhile keeps the typed text, and Save wins", () => {
  it("the field holds T, neither S1 nor S0, and Save sends exactly T to A's id", async () => {
    const { calls, user } = await typedThenChangedOnServer();

    expect(fieldOf(noteA)).toHaveValue(T);

    await saveEdit(user, noteA);
    await untilShown(noteA, T);

    expect(writes(calls).filter((call) => call.method === "PUT")).toEqual([
      { method: "PUT", url: noteUrl(noteA.id), body: { text: T } },
    ]);
  });

  it("contrast: Cancel shows the server's newest text S1, not S0, and sends no PUT", async () => {
    const { calls, user } = await typedThenChangedOnServer();

    await cancelEdit(user, noteA);
    await settle();

    expect(fieldOf(noteA)).toBeNull();
    expect(cardTextOf(noteA)).toBe(S1);
    expect(calls.filter((call) => call.method === "PUT")).toEqual([]);
  });
});
