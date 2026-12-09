import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import { messages } from "../../../src/i18n/pl";
import {
  addNote,
  editText,
  fieldOf,
  itemOf,
  openVisitView,
  ownNote,
  readsAfter,
  SAVE,
  saveEdit,
  settle,
  untilShown,
  VISIT_URL,
} from "../../support/note-edits";
import {
  NOT_FOUND,
  NOT_PERMITTED,
  noteList,
  noteUrl,
  sequence,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
} from "../../support/notes-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 R-01, QA: A's save is pending when a sibling add's re-read drops A's edit (a notes list
// answered 404, or a list without A); a second add lists A again and the rep opens A's edit anew.
// The pending save's late answer belongs to the edit it was sent from, which no longer exists, so
// it must neither clear nor close the new edit, nor mark it with a refusal. Unlike the developer's
// R-01 tests, no Cancel is pressed here: the edit is opened again only after a prune, so a token
// raised on Cancel instead of on each opening does not pass. Contrast: when the re-read keeps A,
// the same late 200 does reach A's edit and closes it. Device in New York, every answer stubbed,
// synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const T1 = "Poprawka wysłana przed odświeżeniem.";
const T2 = "Poprawka wpisana po ponownym otwarciu.";
const B_TEXT = "Notatka dodana w trakcie zapisu.";
const D_TEXT = "Druga notatka dodana później.";

const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");
const noteB = ownNote(B_TEXT, "2026-11-21T10:30:00Z");
const noteD = ownNote(D_TEXT, "2026-11-22T11:45:00Z");
const savedA: Note = { ...noteA, text: T1 };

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

// A's save of T1 answers whenever `first` is resolved; the add of B is re-read as `gone`, the add of
// D lists A again as the caller's own, and the rep opens A's edit anew and types T2.
async function reopenedAfterPrune(gone: NoteReply) {
  const first = deferred<NoteReply>();
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(
      noteList(noteA),
      gone,
      noteList(noteD, noteB, noteA),
      noteList(noteD, noteB, savedA),
    ),
    [`POST ${NOTES}`]: sequence({ status: 201, body: noteB }, { status: 201, body: noteD }),
    [`PUT ${noteUrl(noteA.id)}`]: () => first.promise,
  });
  const user = await openVisitView();
  await editText(user, noteA, T1);
  await saveEdit(user, noteA);
  expect(fieldOf(noteA)).toHaveAttribute("readonly");

  await addNote(user, B_TEXT);
  await settle();
  expect(fieldOf(noteA)).toBeNull();
  await addNote(user, D_TEXT);
  await untilShown(noteD, D_TEXT);
  expect(fieldOf(noteA)).toBeNull();

  await editText(user, noteA, T2);
  return { ...stub, first };
}

function expectReopenedEditIntact() {
  const field = fieldOf(noteA);
  expect(field).toHaveValue(T2);
  expect(field).not.toHaveAttribute("readonly");
  expect(within(itemOf(noteA)).getByRole("button", { name: SAVE })).toBeEnabled();
  expect(within(itemOf(noteA)).queryByRole("alert")).toBeNull();
}

describe("R-01 (QA): a save answering after its edit was dropped by a re-read does not land on A's edit opened again", () => {
  it("after a notes list answered 404, a late 200 neither clears the re-opened edit's text nor closes it", async () => {
    const { calls, first } = await reopenedAfterPrune(NOT_FOUND);
    // The two adds' re-reads already follow the PUT; the late 200 adds one more.
    expect(readsAfter(calls, "PUT", noteUrl(noteA.id), NOTES)).toBe(2);

    first.resolve({ status: 200, body: savedA });
    await waitFor(() => {
      expect(readsAfter(calls, "PUT", noteUrl(noteA.id), NOTES)).toBe(3);
    });
    await settle();

    expectReopenedEditIntact();
  });

  it("after a list without A, a late 403 puts no refusal on the re-opened edit", async () => {
    const { first } = await reopenedAfterPrune(noteList(noteB));

    first.resolve(NOT_PERMITTED);
    await settle();

    expectReopenedEditIntact();
    expect(screen.queryByText(messages.note.editNotPermitted)).toBeNull();
  });

  it("contrast: when the re-read keeps A's edit, the same late 200 reaches it and closes it", async () => {
    const first = deferred<NoteReply>();
    const { calls } = stubNoteApi({
      [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
      [`GET ${NOTES}`]: sequence(noteList(noteA), noteList(noteB, noteA), noteList(noteB, savedA)),
      [`POST ${NOTES}`]: { status: 201, body: noteB },
      [`PUT ${noteUrl(noteA.id)}`]: () => first.promise,
    });
    const user = await openVisitView();
    await editText(user, noteA, T1);
    await saveEdit(user, noteA);
    await addNote(user, B_TEXT);
    await untilShown(noteB, B_TEXT);
    expect(fieldOf(noteA)).toHaveAttribute("readonly");

    first.resolve({ status: 200, body: savedA });
    await waitFor(() => {
      expect(readsAfter(calls, "PUT", noteUrl(noteA.id), NOTES)).toBe(1);
    });
    await untilShown(noteA, T1);

    expect(fieldOf(noteA)).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent(messages.note.edited);
  });
});
