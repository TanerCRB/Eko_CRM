import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import {
  action,
  actionList,
  noteActionsUrl,
  sequence as actionSequence,
  stubActionApi,
} from "../../support/actions-http";
import {
  addNote,
  cardTextOf,
  CUSTOMER_URL,
  editText,
  fieldOf,
  itemOf,
  openCustomerNotes,
  openVisitView,
  ownNote,
  readsAfter,
  saveEdit,
  settle,
  untilShown,
} from "../../support/note-edits";
import {
  customerNotesUrl,
  CUSTOMER_ID,
  FARM_RECORD,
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

// EKO-4-09 K-01: a rep typing a correction to note A keeps the typed text when a new note added on
// the same screen has the list read again. The check is made only after the re-read answered (the
// base hides the list while it is pending, #308). Device in New York, every answer stubbed,
// synthetic values only (ADR-0005).
inDeviceZone();

const TYPED = "Zmieniona treść ąę";
const A_TEXT = "Rozmowa o nawozach na wiosnę.";
const B_TEXT = "Klient prosi o ofertę na siew.";
const NOTES = visitNotesUrl(VISIT_ID);
const VISIT_URL = `/api/visits/${VISIT_ID}`;

const noteA = ownNote(A_TEXT, "2026-11-20T09:15:00Z");
const noteB = ownNote(B_TEXT, "2026-11-21T10:30:00Z");

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Klienci");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function created(shown: Note): NoteReply {
  return { status: 201, body: shown };
}

// The visit view listing A, then [B, A] after the add, and whatever `edit` answers A's save.
async function visitWithA(
  edit: NoteReply | (() => Promise<NoteReply>) = { status: 200, body: noteA },
  reads: NoteReply[] = [noteList(noteA), noteList(noteB, noteA)],
) {
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: sequence(...reads),
    [`POST ${NOTES}`]: created(noteB),
    [`PUT ${noteUrl(noteA.id)}`]: edit,
  });
  const user = await openVisitView();
  return { ...stub, user };
}

async function addB(user: Awaited<ReturnType<typeof openVisitView>>) {
  await addNote(user, B_TEXT);
  await untilShown(noteB, B_TEXT);
}

describe("K-01: an unsaved edit survives the re-read caused by adding a new note", () => {
  it("after B is added and the list is read again, A's field still holds the typed text", async () => {
    const { calls, user } = await visitWithA();
    await editText(user, noteA, TYPED);

    await addB(user);

    expect(readsAfter(calls, "POST", NOTES, NOTES)).toBe(1);
    expect(cardTextOf(noteB)).toBe(B_TEXT);
    expect(fieldOf(noteA)).toHaveValue(TYPED);
    expect(within(itemOf(noteA)).getByRole("button", { name: "Zapisz notatkę" })).toBeVisible();
    expect(within(itemOf(noteA)).getByRole("button", { name: "Anuluj" })).toBeVisible();
  });

  it("contrast: A's edit saved before B is added shows the server's text and no field", async () => {
    const normalised: Note = { ...noteA, text: "x" };
    const { calls, user } = await visitWithA({ status: 200, body: normalised }, [
      noteList(noteA),
      noteList(normalised),
      noteList(noteB, normalised),
    ]);
    await editText(user, noteA, "  x  ");
    await saveEdit(user, noteA);
    await untilShown(noteA, "x");

    await addB(user);

    expect(calls.find((call) => call.method === "PUT")?.body).toEqual({ text: "  x  " });
    expect(cardTextOf(noteA)).toBe("x");
    expect(fieldOf(noteA)).toBeNull();
  });
});

describe("K-01 edges", () => {
  it("the same on the customer view: a customer-level note added keeps A's typed text", async () => {
    const customerA = ownNote(A_TEXT, "2026-11-20T09:15:00Z", { visit_id: null });
    const customerB = ownNote(B_TEXT, "2026-11-21T10:30:00Z", { visit_id: null });
    const url = customerNotesUrl(CUSTOMER_ID);
    const { calls } = stubNoteApi({
      [`GET ${CUSTOMER_URL}`]: { status: 200, body: FARM_RECORD },
      [`GET ${url}`]: sequence(noteList(customerA), noteList(customerB, customerA)),
      [`POST ${url}`]: created(customerB),
    });
    const user = await openCustomerNotes();
    await editText(user, customerA, TYPED);

    await addNote(user, B_TEXT);
    await untilShown(customerB, B_TEXT);

    expect(readsAfter(calls, "POST", url, url)).toBe(1);
    expect(fieldOf(customerA)).toHaveValue(TYPED);
  });

  it("a field emptied before the add stays empty and is not refilled", async () => {
    const { user } = await visitWithA();
    await editText(user, noteA, "");

    await addB(user);

    expect(fieldOf(noteA)).toHaveValue("");
  });

  it("10 001 typed characters are kept verbatim", async () => {
    const long = "ż".repeat(10_001);
    const { user } = await visitWithA();
    await editText(user, noteA, long);

    await addB(user);

    expect(fieldOf(noteA)?.value).toBe(long);
  });

  it("leading and trailing spaces, Polish diacritics and markup stay verbatim, shown as text", async () => {
    const typed = "  <b>x</b> zażółć gęślą jaźń  ";
    const { user } = await visitWithA();
    await editText(user, noteA, typed);

    await addB(user);

    expect(fieldOf(noteA)?.value).toBe(typed);
    expect(itemOf(noteA).querySelector("b")).toBeNull();
  });

  it("A's save in flight when B's re-read answers: the field stays read-only, then shows the server's text", async () => {
    const pending = deferred<NoteReply>();
    const fromServer: Note = { ...noteA, text: "Zmieniona treść ąę." };
    const { user } = await visitWithA(() => pending.promise, [
      noteList(noteA),
      noteList(noteB, noteA),
      noteList(noteB, fromServer),
    ]);
    await editText(user, noteA, TYPED);
    await saveEdit(user, noteA);

    await addB(user);

    expect(fieldOf(noteA)).toHaveValue(TYPED);
    expect(fieldOf(noteA)).toHaveAttribute("readonly");
    pending.resolve({ status: 200, body: fromServer });
    await untilShown(noteA, fromServer.text);
    expect(fieldOf(noteA)).toBeNull();
  });
});

describe("K-01 regression: EKO-4-06 re-reads of a note's actions leave A's edit as it was", () => {
  it("an action created from note A while A's edit is open keeps A's field and text", async () => {
    const created = action({ note_id: noteA.id, description: "Zadzwonić do klienta" });
    const { calls } = stubActionApi({
      [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
      [`GET ${NOTES}`]: { status: 200, body: { items: [noteA] } },
      [`GET ${noteActionsUrl(noteA.id)}`]: actionSequence(actionList(), actionList(created)),
      [`POST /api/actions`]: { status: 201, body: created },
    });
    const user = await openVisitView();
    await editText(user, noteA, TYPED);
    await user.click(within(itemOf(noteA)).getByRole("button", { name: /^Pokaż zadania z notatki/ }));
    const region = await within(itemOf(noteA)).findByRole("region", { name: "Zadania z notatki" });
    await user.type(within(region).getByRole("textbox", { name: /^Nowe zadanie/ }), created.description);
    await user.click(within(region).getByRole("button", { name: "Dodaj zadanie" }));

    expect(await within(itemOf(noteA)).findByText(created.description)).toBeVisible();
    await settle();
    expect(calls.filter((call) => call.url === NOTES)).toHaveLength(1);
    expect(fieldOf(noteA)).toHaveValue(TYPED);
  });

  it("an archive on the customer view keeps A's field and text", async () => {
    const customerA = ownNote(A_TEXT, "2026-11-20T09:15:00Z", { visit_id: null });
    const { calls } = stubActionApi({
      [`GET ${CUSTOMER_URL}`]: { status: 200, body: FARM_RECORD },
      [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: { status: 200, body: { items: [customerA] } },
      [`GET ${noteActionsUrl(customerA.id)}`]: actionSequence(
        actionList(action({ note_id: customerA.id })),
        actionList(action({ note_id: customerA.id, status: "cancelled" })),
      ),
      [`POST ${CUSTOMER_URL}/archive`]: { status: 200, body: { ...FARM_RECORD, archived: true } },
    });
    const user = await openCustomerNotes();
    await editText(user, customerA, TYPED);
    await user.click(within(itemOf(customerA)).getByRole("button", { name: /^Pokaż zadania z notatki/ }));
    await within(itemOf(customerA)).findByRole("list", { name: "Zadania z notatki" });

    await user.click(screen.getByRole("button", { name: "Archiwizuj klienta" }));
    const dialog = await screen.findByRole("dialog", { name: "Zarchiwizować tego klienta?" });
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.url === noteActionsUrl(customerA.id))).toHaveLength(2);
    });
    await within(itemOf(customerA)).findAllByText("Anulowane", { selector: ".badge" });
    expect(fieldOf(customerA)).toHaveValue(TYPED);
  });
});
