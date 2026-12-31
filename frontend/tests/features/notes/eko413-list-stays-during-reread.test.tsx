import { act, configure, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import {
  addNote,
  cardTextOf,
  editButtonOf,
  editText,
  openVisitView,
  ownNote,
  saveEdit,
  settle,
  VISIT_URL,
} from "../../support/note-edits";
import {
  noteList,
  noteUrl,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
} from "../../support/notes-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-13: the last listed notes stay while the list is read again after a write (#308), and of
// two overlapping reads only the newer one's answer is shown, whichever arrives first (#306).
// Every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();
// The lazy visits screen can take longer than the default second on a loaded machine.
configure({ asyncUtilTimeout: 5_000 });

const NOTES = visitNotesUrl(VISIT_ID);
const LOADING = "Ładowanie…";
const READ_FAILED = "Nie udało się wczytać notatek.";

const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");
const noteB = ownNote("Klient prosi o ofertę na siew.", "2026-11-21T10:30:00Z");
const noteC = ownNote("Termin dostawy ustalony.", "2026-11-22T11:45:00Z");
const editedA: Note = { ...noteA, text: "Rozmowa o nawozach na jesień." };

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

// The visit view listing A; its later note reads are held until the test answers them, in order.
async function openWithHeldRereads() {
  const held = [deferred<NoteReply>(), deferred<NoteReply>()] as const;
  let reads = 0;
  let adds = 0;
  stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: () => {
      reads += 1;
      const later = held[reads - 2];
      return later === undefined ? Promise.resolve(noteList(noteA)) : later.promise;
    },
    [`POST ${NOTES}`]: () => {
      adds += 1;
      return Promise.resolve<NoteReply>({ status: 201, body: adds === 1 ? noteB : noteC });
    },
    [`PUT ${noteUrl(noteA.id)}`]: { status: 200, body: editedA },
  });
  const user = await openVisitView();
  return { user, held, reads: () => reads };
}

async function answer(held: { resolve: (reply: NoteReply) => void }, reply: NoteReply) {
  act(() => {
    held.resolve(reply);
  });
  await settle();
}

describe("#308: the list stays while it is read again", () => {
  it("after an add, the listed notes stay until the answer replaces them", async () => {
    const { user, held, reads } = await openWithHeldRereads();

    await addNote(user, noteB.text);
    await vi.waitFor(() => {
      expect(reads()).toBe(2);
    });
    await settle();

    expect(cardTextOf(noteA)).toBe(noteA.text);
    expect(screen.queryByText(LOADING)).toBeNull();
    expect(screen.getByRole("list", { name: "Notatki" })).toHaveAttribute("aria-busy", "true");
    // Not optimistic: the new note is shown only once the server lists it.
    expect(screen.queryByText(noteB.text)).toBeNull();

    await answer(held[0], noteList(noteB, noteA));
    expect(cardTextOf(noteB)).toBe(noteB.text);
    expect(screen.getByRole("list", { name: "Notatki" })).toHaveAttribute("aria-busy", "false");
  });

  it("contrast: a failed re-read replaces the list with the read failure", async () => {
    const { user, held } = await openWithHeldRereads();
    await addNote(user, noteB.text);

    await answer(held[0], { status: 500, body: { detail: "internal error" } });

    expect(screen.getByText(READ_FAILED)).toBeVisible();
    expect(screen.queryByRole("list", { name: "Notatki" })).toBeNull();
  });

  it("a just saved note cannot be edited from its old text; the edit is offered on the answer", async () => {
    const { user, held } = await openWithHeldRereads();
    await editText(user, noteA, editedA.text);
    await saveEdit(user, noteA);
    await settle();

    expect(cardTextOf(noteA)).toBe(noteA.text);
    expect(editButtonOf(noteA)).toBeDisabled();

    await answer(held[0], noteList(editedA));
    expect(cardTextOf(noteA)).toBe(editedA.text);
    expect(editButtonOf(noteA)).toBeEnabled();
  });
});

describe("#306: a late answer to an older read never shows", () => {
  async function overlapping() {
    const opened = await openWithHeldRereads();
    await addNote(opened.user, noteB.text);
    await settle();
    await addNote(opened.user, noteC.text);
    await vi.waitFor(() => {
      expect(opened.reads()).toBe(3);
    });
    return opened;
  }

  it("the older answer arriving last leaves the newer list shown", async () => {
    const { held } = await overlapping();

    await answer(held[1], noteList(noteC, noteB, noteA));
    await answer(held[0], noteList(noteB, noteA));

    expect(cardTextOf(noteC)).toBe(noteC.text);
  });

  it("the older answer arriving first is not shown either", async () => {
    const { held } = await overlapping();

    await answer(held[0], noteList(noteB, noteA));
    expect(screen.queryByText(noteB.text)).toBeNull();

    await answer(held[1], noteList(noteC, noteB, noteA));
    expect(cardTextOf(noteC)).toBe(noteC.text);
  });
});
