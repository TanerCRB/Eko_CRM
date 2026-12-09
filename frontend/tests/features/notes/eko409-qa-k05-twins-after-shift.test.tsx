import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import {
  addNote,
  cardTextOf,
  editButtonOf,
  editText,
  fieldOf,
  openVisitView,
  ownNote,
  untilShown,
  VISIT_URL,
} from "../../support/note-edits";
import {
  noteList,
  sequence,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 K-05 (a), QA: the edge "twins" checked where the shift happens, before any Save. Notes
// A and C carry identical text; one of them is edited, a new note B is added on top, and the
// re-read moves both down one place. The open edit stays on the note it was opened on, and only
// there: the other twin shows its card and its own edit control. The existing K-05 (a) tests
// assert after Save, where an edit tied to the text (both twins open, both closed by one Save)
// leaves no trace, and an edit tied to the position only fails a helper. Device in New York,
// every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const T = "Poprawka wpisana teraz.";
const TWIN_TEXT = "Ta sama treść w dwóch notatkach.";
const B_TEXT = "Nowa notatka po rozmowie.";

// A newer than C, both with the same text; B is added on top of them.
const noteA = ownNote(TWIN_TEXT, "2026-11-20T09:15:00Z");
const noteC = ownNote(TWIN_TEXT, "2026-11-19T08:00:00Z");
const noteB = ownNote(B_TEXT, "2026-11-21T10:30:00Z");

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

// `edited` opened and typed, then B added; the re-read lists B, A, C.
async function shiftedWithOpen(edited: Note) {
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(noteList(noteA, noteC), noteList(noteB, noteA, noteC)),
    [`POST ${NOTES}`]: { status: 201, body: noteB },
  });
  const user = await openVisitView();
  await editText(user, edited, T);
  await addNote(user, B_TEXT);
  await untilShown(noteB, B_TEXT);
  return stub;
}

describe("K-05 (a), QA: after the shift the open edit is on its own twin only", () => {
  it("C's edit, opened before B is added, is open on C with T while A shows its card and its edit control", async () => {
    const { calls } = await shiftedWithOpen(noteC);

    expect(fieldOf(noteC)).toHaveValue(T);
    expect(fieldOf(noteA)).toBeNull();
    expect(cardTextOf(noteA)).toBe(TWIN_TEXT);
    expect(editButtonOf(noteA)).not.toBeNull();
    expect(fieldOf(noteB)).toBeNull();
    expect(calls.filter((call) => call.method === "PUT")).toEqual([]);
  });

  it("contrast: A's edit instead is open on A with T while C shows its card and its edit control", async () => {
    const { calls } = await shiftedWithOpen(noteA);

    expect(fieldOf(noteA)).toHaveValue(T);
    expect(fieldOf(noteC)).toBeNull();
    expect(cardTextOf(noteC)).toBe(TWIN_TEXT);
    expect(editButtonOf(noteC)).not.toBeNull();
    expect(fieldOf(noteB)).toBeNull();
    expect(calls.filter((call) => call.method === "PUT")).toEqual([]);
  });
});
