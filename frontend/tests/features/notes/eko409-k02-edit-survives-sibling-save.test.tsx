import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import {
  cancelEdit,
  cardTextOf,
  editText,
  fieldOf,
  openVisitView,
  ownNote,
  readsAfter,
  saveEdit,
  untilShown,
  VISIT_URL,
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

// EKO-4-09 K-02 (gate-1 G-2 A): each note's edit belongs to that note, so a save of note B's edit
// and the re-read it causes leave note A's unsaved text in A's field. Device in New York, every
// answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const T_A = "Poprawka do notatki A";
const T_B = "  Poprawka do notatki B  ";

const noteA = ownNote("Pierwsza rozmowa o nawozach.", "2026-11-20T09:15:00Z");
const noteB = ownNote("Druga rozmowa o siewie.", "2026-11-21T10:30:00Z");
const savedB: Note = { ...noteB, text: "Poprawka do notatki B" };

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

async function visitWithAAndB() {
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(noteList(noteB, noteA), noteList(savedB, noteA)),
    [`PUT ${noteUrl(noteB.id)}`]: { status: 200, body: savedB },
  });
  const user = await openVisitView();
  return { ...stub, user };
}

describe("K-02: an unsaved edit survives the re-read caused by saving another note's edit", () => {
  it("B's saved edit re-reads the list once, A's field still holds T_A, B shows the server's text", async () => {
    const { calls, user } = await visitWithAAndB();
    await editText(user, noteA, T_A);
    await editText(user, noteB, T_B);
    expect(fieldOf(noteA)).toHaveValue(T_A);

    await saveEdit(user, noteB);
    await untilShown(noteB, savedB.text);

    expect(readsAfter(calls, "PUT", noteUrl(noteB.id), NOTES)).toBe(1);
    expect(fieldOf(noteA)).toHaveValue(T_A);
    expect(cardTextOf(noteB)).toBe(savedB.text);
    expect(fieldOf(noteB)).toBeNull();
    expect(calls.filter((call) => call.method === "PUT")).toEqual([
      { method: "PUT", url: noteUrl(noteB.id), body: { text: T_B } },
    ]);
  });
});

describe("K-02 edges", () => {
  it("opening and then cancelling B's edit leaves A's text as it was", async () => {
    const { calls, user } = await visitWithAAndB();
    await editText(user, noteA, T_A);
    await editText(user, noteB, T_B);

    await cancelEdit(user, noteB);

    expect(fieldOf(noteB)).toBeNull();
    expect(cardTextOf(noteB)).toBe(noteB.text);
    expect(fieldOf(noteA)).toHaveValue(T_A);
    expect(calls.filter((call) => call.method !== "GET")).toEqual([]);
  });
});
