import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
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
  queryItemOf,
  saveEdit,
  settle,
  untilShown,
  VISIT_URL,
} from "../../support/note-edits";
import {
  NOT_FOUND,
  noteList,
  noteUrl,
  sequence,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 K-05: the kept text belongs to its note's identifier, never to a position in the list or
// to the note's text; adding a note moves every existing note down one place (newest first, G-10 A).
// A note the latest answer no longer lists, or no longer says the caller wrote, keeps no edit
// (ADR-0003-C46). Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const T = "Poprawka wpisana teraz.";
const TWIN_TEXT = "Ta sama treść w dwóch notatkach.";
const B_TEXT = "Nowa notatka po rozmowie.";
const SECOND = "Jeszcze jedna notatka.";

// A newer than C, both with the same text; B is added on top of them.
const noteA = ownNote(TWIN_TEXT, "2026-11-20T09:15:00Z");
const noteC = ownNote(TWIN_TEXT, "2026-11-19T08:00:00Z");
const noteB = ownNote(B_TEXT, "2026-11-21T10:30:00Z");
const noteD = ownNote(SECOND, "2026-11-22T11:45:00Z");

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

function puts(calls: readonly { method: string; url: string; body: unknown }[]) {
  return calls.filter((call) => call.method === "PUT");
}

describe("K-05 (a): a kept edit goes to its own note after the list shifts", () => {
  async function shifted(edited: Note) {
    const saved: Note = { ...edited, text: T };
    const after = (shown: Note) => (shown.id === edited.id ? saved : shown);
    const stub = stubNoteApi({
      [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
      [`GET ${NOTES}`]: sequence(
        noteList(noteA, noteC),
        noteList(noteB, noteA, noteC),
        noteList(after(noteB), after(noteA), after(noteC)),
      ),
      [`POST ${NOTES}`]: { status: 201, body: noteB },
      [`PUT ${noteUrl(noteA.id)}`]: { status: 200, body: { ...noteA, text: T } },
      [`PUT ${noteUrl(noteC.id)}`]: { status: 200, body: { ...noteC, text: T } },
    });
    const user = await openVisitView();
    await editText(user, edited, T);
    await addNote(user, B_TEXT);
    await untilShown(noteB, B_TEXT);
    await saveEdit(user, edited);
    await untilShown(edited, T);
    return stub;
  }

  it("C's edit, saved after B is added on top, is one PUT to C's id; A shows its own text", async () => {
    const { calls } = await shifted(noteC);

    expect(puts(calls)).toEqual([{ method: "PUT", url: noteUrl(noteC.id), body: { text: T } }]);
    expect(cardTextOf(noteA)).toBe(TWIN_TEXT);
    expect(fieldOf(noteA)).toBeNull();
    expect(fieldOf(noteB)).toBeNull();
  });

  it("contrast: A's edit instead goes to A's id, and C shows its own text", async () => {
    const { calls } = await shifted(noteA);

    expect(puts(calls)).toEqual([{ method: "PUT", url: noteUrl(noteA.id), body: { text: T } }]);
    expect(cardTextOf(noteC)).toBe(TWIN_TEXT);
    expect(fieldOf(noteC)).toBeNull();
  });
});

describe("K-05 (b): an edit never outlives its note in the latest answer", () => {
  // A open with T; the add re-read answers `gone`; a second add lists A again as the caller's own,
  // so an edit merely hidden rather than dropped would come back.
  async function dropped(gone: NoteReply) {
    const stub = stubNoteApi({
      [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
      [`GET ${NOTES}`]: sequence(noteList(noteA), gone, noteList(noteD, noteB, noteA)),
      [`POST ${NOTES}`]: sequence({ status: 201, body: noteB }, { status: 201, body: noteD }),
      [`PUT ${noteUrl(noteA.id)}`]: { status: 200, body: noteA },
    });
    const user = await openVisitView();
    await editText(user, noteA, T);
    await addNote(user, B_TEXT);
    await settle();
    return { ...stub, user };
  }

  async function listedAgain(user: Awaited<ReturnType<typeof openVisitView>>) {
    await addNote(user, SECOND);
    await untilShown(noteD, SECOND);
    await settle();
  }

  it("a re-read that no longer lists A leaves no field for A, even once A is listed again", async () => {
    const { calls, user } = await dropped(noteList(noteB));
    await untilShown(noteB, B_TEXT);

    expect(queryItemOf(noteA)).toBeNull();
    expect(screen.queryByDisplayValue(T)).toBeNull();

    await listedAgain(user);
    expect(fieldOf(noteA)).toBeNull();
    expect(cardTextOf(noteA)).toBe(TWIN_TEXT);
    expect(screen.queryByDisplayValue(T)).toBeNull();
    expect(puts(calls)).toEqual([]);
  });

  it("a re-read that lists A as not the caller's leaves no field and no edit control on A", async () => {
    const { calls, user } = await dropped(noteList(noteB, { ...noteA, authored_by_caller: false }));
    await untilShown(noteB, B_TEXT);

    expect(cardTextOf(noteA)).toBe(TWIN_TEXT);
    expect(fieldOf(noteA)).toBeNull();
    expect(editButtonOf(noteA)).toBeNull();
    expect(screen.queryByDisplayValue(T)).toBeNull();

    await listedAgain(user);
    expect(fieldOf(noteA)).toBeNull();
    expect(screen.queryByDisplayValue(T)).toBeNull();
    expect(puts(calls)).toEqual([]);
  });

  it("a notes list answered 404 on the visit view leaves no field for A, even once A is listed again", async () => {
    const { calls, user } = await dropped(NOT_FOUND);
    expect(await screen.findByText("Nie znaleziono tej wizyty wśród Twoich wizyt.")).toBeVisible();

    expect(fieldOf(noteA)).toBeNull();
    expect(screen.queryByDisplayValue(T)).toBeNull();

    await listedAgain(user);
    expect(fieldOf(noteA)).toBeNull();
    expect(screen.queryByDisplayValue(T)).toBeNull();
    expect(puts(calls)).toEqual([]);
  });

  it("contrast: a re-read listing A unchanged and still the caller's keeps A's field with T", async () => {
    const { calls } = await dropped(noteList(noteB, noteA));
    await untilShown(noteB, B_TEXT);

    expect(fieldOf(noteA)).toHaveValue(T);
    expect(puts(calls)).toEqual([]);
  });
});
