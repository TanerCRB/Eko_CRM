import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import { messages } from "../../../src/i18n/pl";
import {
  addNote,
  cancelEdit,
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
  type User,
} from "../../support/note-edits";
import {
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

// EKO-4-09 Reviewer R-01: a save of A's edit is pending when the rep cancels it and opens A's edit
// again. The late answer belongs to the edit it was sent from, so it neither clears nor closes the
// edit opened after it (200) nor marks that edit with a refusal it never earned (403). The same
// holds when the form was shown again by a sibling re-read before Cancel. Device in New York, every
// answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const T1 = "Pierwsza poprawka ąę";
const T2 = "Druga poprawka, jeszcze nie zapisana";
const B_TEXT = "Klient prosi o ofertę na siew.";

const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");
const noteB = ownNote(B_TEXT, "2026-11-21T10:30:00Z");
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

// A's first save answers whenever `first` is resolved.
async function visitWithHeldSave(lists: NoteReply[]) {
  const first = deferred<NoteReply>();
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(...lists),
    [`POST ${NOTES}`]: { status: 201, body: noteB },
    [`PUT ${noteUrl(noteA.id)}`]: () => first.promise,
  });
  const user = await openVisitView();
  await editText(user, noteA, T1);
  await saveEdit(user, noteA);
  expect(fieldOf(noteA)).toHaveAttribute("readonly");
  return { ...stub, first, user };
}

async function cancelAndReopen(user: User) {
  await cancelEdit(user, noteA);
  expect(fieldOf(noteA)).toBeNull();
  await editText(user, noteA, T2);
}

function expectReopenedEditIntact() {
  const field = fieldOf(noteA);
  expect(field).toHaveValue(T2);
  expect(field).not.toHaveAttribute("readonly");
  expect(within(itemOf(noteA)).getByRole("button", { name: SAVE })).toBeEnabled();
  expect(within(itemOf(noteA)).queryByRole("alert")).toBeNull();
}

describe("R-01: a save answering after Cancel does not land on A's edit opened again", () => {
  it("a late 200 neither clears the re-opened edit's typed text nor closes it", async () => {
    const { calls, first, user } = await visitWithHeldSave([noteList(noteA), noteList(savedA)]);
    await cancelAndReopen(user);

    first.resolve({ status: 200, body: savedA });
    await waitFor(() => {
      expect(readsAfter(calls, "PUT", noteUrl(noteA.id), NOTES)).toBe(1);
    });
    await settle();

    expectReopenedEditIntact();
  });

  it("a late 403 puts no refusal on the re-opened edit", async () => {
    const { first, user } = await visitWithHeldSave([noteList(noteA)]);
    await cancelAndReopen(user);

    first.resolve(NOT_PERMITTED);
    await settle();

    expectReopenedEditIntact();
    expect(screen.queryByText(messages.note.editNotPermitted)).toBeNull();
  });

  it("the same after a sibling re-read showed the form again before Cancel: a late 200 keeps the new edit", async () => {
    const { calls, first, user } = await visitWithHeldSave([
      noteList(noteA),
      noteList(noteB, noteA),
      noteList(noteB, savedA),
    ]);
    await addNote(user, B_TEXT);
    await untilShown(noteB, B_TEXT);
    expect(fieldOf(noteA)).toHaveAttribute("readonly");
    await cancelAndReopen(user);

    first.resolve({ status: 200, body: savedA });
    await waitFor(() => {
      expect(readsAfter(calls, "PUT", noteUrl(noteA.id), NOTES)).toBe(1);
    });
    await settle();

    expectReopenedEditIntact();
  });
});
