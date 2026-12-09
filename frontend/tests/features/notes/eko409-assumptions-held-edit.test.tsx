import { screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  addNote,
  editText,
  fieldOf,
  itemOf,
  openVisitView,
  ownNote,
  queryItemOf,
  saveEdit,
  untilShown,
  VISIT_URL,
} from "../../support/note-edits";
import {
  noteList,
  noteUrl,
  sequence,
  stubNoteApi,
  TEXT_REJECTED,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 assumptions A-01 and A-02, for the human at gate 2: a failed read of the notes list says
// nothing about which notes exist, so it drops no open edit; and an open edit keeps its own 422
// message across a re-read. Device in New York, every answer stubbed, synthetic values only.
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const T = "Poprawka wpisana teraz.";
const B_TEXT = "Nowa notatka po rozmowie.";
const REJECTED = "Wpisz treść notatki, najwyżej 10 000 znaków.";

const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");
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

describe("A-01: a failed read of the notes list keeps the open edit for the next answer", () => {
  it("after a 500 re-read and a retry listing A, A's field holds the typed text", async () => {
    stubNoteApi({
      [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
      [`GET ${NOTES}`]: sequence(
        noteList(noteA),
        { status: 500, body: { detail: "internal error" } },
        noteList(noteB, noteA),
      ),
      [`POST ${NOTES}`]: { status: 201, body: noteB },
    });
    const user = await openVisitView();
    await editText(user, noteA, T);

    await addNote(user, B_TEXT);
    expect(await screen.findByText("Nie udało się wczytać notatek.")).toBeVisible();
    expect(queryItemOf(noteA)).toBeNull();
    await user.click(screen.getByRole("button", { name: "Spróbuj ponownie" }));
    await untilShown(noteB, B_TEXT);

    expect(fieldOf(noteA)).toHaveValue(T);
  });
});

describe("A-02: an open edit keeps its own 422 message across a re-read", () => {
  it("A's rejected text stays marked after B is added", async () => {
    stubNoteApi({
      [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
      [`GET ${NOTES}`]: sequence(noteList(noteA), noteList(noteB, noteA)),
      [`POST ${NOTES}`]: { status: 201, body: noteB },
      [`PUT ${noteUrl(noteA.id)}`]: TEXT_REJECTED,
    });
    const user = await openVisitView();
    await editText(user, noteA, T);
    await saveEdit(user, noteA);
    expect(await within(itemOf(noteA)).findByText(REJECTED)).toBeVisible();

    await addNote(user, B_TEXT);
    await untilShown(noteB, B_TEXT);

    expect(fieldOf(noteA)).toHaveValue(T);
    expect(fieldOf(noteA)).toHaveAttribute("aria-invalid", "true");
    expect(within(itemOf(noteA)).getByText(REJECTED)).toBeVisible();
  });
});
