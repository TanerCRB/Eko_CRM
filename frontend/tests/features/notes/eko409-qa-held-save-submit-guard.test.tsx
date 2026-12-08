import { fireEvent, waitFor } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  addNote,
  editText,
  fieldOf,
  openVisitView,
  ownNote,
  saveEdit,
  settle,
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
  type NoteReply,
} from "../../support/notes-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 K-05 edge "a double submit after the re-read still sends one PUT", QA: A's save is
// pending when a note added elsewhere has the list read again. The list is unmounted while that
// re-read is pending, so A's form comes back as a new form whose own in-flight marker is clear;
// only the held draft still knows A's save is pending. A submit of that form (the button is
// disabled, so the submit is fired on the form itself) must send nothing. The contrast changes one
// element: A's first save has already answered (refused) when the form is submitted again, and the
// second submit is sent. Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const TYPED = "Zmieniona treść ąę";
const B_TEXT = "Klient prosi o ofertę na siew.";
const SERVER_ERROR: NoteReply = { status: 500, body: { detail: "internal error" } };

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

// A's first save answers whenever `first` is resolved; any later save answers 200 at once.
async function pendingSaveThenAdd() {
  const first = deferred<NoteReply>();
  let saves = 0;
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(noteList(noteA), noteList(noteB, noteA)),
    [`POST ${NOTES}`]: { status: 201, body: noteB },
    [`PUT ${noteUrl(noteA.id)}`]: () => {
      saves += 1;
      return saves === 1 ? first.promise : Promise.resolve<NoteReply>({ status: 200, body: noteA });
    },
  });
  const user = await openVisitView();
  await editText(user, noteA, TYPED);
  await saveEdit(user, noteA);
  await addNote(user, B_TEXT);
  await untilShown(noteB, B_TEXT);
  return { ...stub, first };
}

function formOfA(): HTMLFormElement {
  const form = fieldOf(noteA)?.closest("form");
  if (!(form instanceof HTMLFormElement)) {
    throw new Error("no edit form on note A");
  }
  return form;
}

function putsToA(calls: readonly { method: string; url: string }[]) {
  return calls.filter((call) => call.method === "PUT" && call.url === noteUrl(noteA.id));
}

describe("K-05 edge (QA): the form shown again while A's save is pending sends no second PUT", () => {
  it("a submit of A's form after the re-read, with A's save still pending, sends nothing", async () => {
    const { calls } = await pendingSaveThenAdd();
    expect(fieldOf(noteA)).toHaveAttribute("readonly");

    fireEvent.submit(formOfA());
    await settle();

    expect(putsToA(calls)).toHaveLength(1);
  });

  it("contrast: once A's first save was refused, a submit of the same form sends the second PUT", async () => {
    const { calls, first } = await pendingSaveThenAdd();
    first.resolve(SERVER_ERROR);
    await waitFor(() => {
      expect(fieldOf(noteA)).not.toHaveAttribute("readonly");
    });

    fireEvent.submit(formOfA());
    await settle();

    expect(putsToA(calls)).toHaveLength(2);
  });
});
