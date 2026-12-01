import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note, NoteList } from "../../../src/api/notes";
import type { Visit } from "../../../src/api/visits";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  CUSTOMER_ID,
  customerNotesUrl,
  FARM_RECORD,
  note,
  NOT_FOUND,
  NOT_PERMITTED,
  noteList,
  noteUrl,
  sequence,
  stubNoteApi,
  TEXT_REJECTED,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
  type RecordedCall,
  type ReplySource,
} from "../../support/notes-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-03 K-07, the forms: the add form on a Planned, a Held and a Cancelled visit and at
// customer level; one request per submit, a double click included; an edit sends the text to the
// note's own path; each refused write shows its own message; and the note text and the author's
// name reach neither the location nor the browser's storage. Device in New York, every answer
// stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const NEW_NOTE = "Nowa notatka";
const ADD = "Dodaj notatkę";
const EDIT = /^Edytuj notatkę/;
const NOTE_TEXT = "Treść notatki";
const SAVE = "Zapisz notatkę";
const ADDED = "Notatka zapisana.";
const EDITED = "Zmiany w notatce zapisane.";
const MESSAGES = {
  editNotPermitted: "Tę notatkę może zmienić tylko jej autor.",
  editNotFound: "Nie znaleziono tej notatki wśród notatek, które możesz czytać.",
  textRejected: "Wpisz treść notatki, najwyżej 10 000 znaków.",
  saveFailed: "Nie udało się zapisać notatki. Spróbuj ponownie.",
  addRefusedOnVisit: "Notatkę do tej wizyty może dodać tylko jej opiekun.",
  visitNotFound: "Nie znaleziono tej wizyty wśród Twoich wizyt.",
};

const VISIT_PATH = `/wizyty/${VISIT_ID}`;

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Klienci");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function show(path: string, roles: SessionInfo["roles"]) {
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
}

async function openVisit(
  routes: Record<string, ReplySource>,
  state: Visit["state"] = "planned",
  roles: SessionInfo["roles"] = ["rep"],
) {
  const stub = stubNoteApi({
    [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visitOn(state) },
    [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList(),
    ...routes,
  });
  show(VISIT_PATH, roles);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  return { ...stub, user: userEvent.setup({ delay: null }) };
}

async function openCustomerNotes(
  routes: Record<string, ReplySource>,
  roles: SessionInfo["roles"] = ["rep"],
) {
  const stub = stubNoteApi({
    [`GET /api/customers/${CUSTOMER_ID}`]: { status: 200, body: FARM_RECORD },
    [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: noteList(),
    ...routes,
  });
  show(`/klienci/${CUSTOMER_ID}`, roles);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  const user = userEvent.setup({ delay: null });
  await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));
  await screen.findByRole("heading", { level: 2, name: "Notatki" });
  return { ...stub, user };
}

function writes(calls: readonly RecordedCall[]) {
  return calls.filter((call) => call.method !== "GET");
}

function addField() {
  return screen.queryByRole("textbox", { name: new RegExp(`^${NEW_NOTE}`) });
}

function textOfCards(): (string | null | undefined)[] {
  const list = screen.getByRole("list", { name: "Notatki" });
  return within(list)
    .getAllByRole("article")
    .map((card) => card.querySelector("p.note-text")?.textContent);
}

function refusalTexts(): string[] {
  return Object.values(MESSAGES).filter((text) => screen.queryByText(text) !== null);
}

describe("K-07: the add form is offered on a visit in any state and at customer level", () => {
  it.each(["planned", "held", "cancelled"] as const)(
    "a %s visit offers the add form",
    async (state) => {
      await openVisit({}, state);

      expect(await screen.findByRole("textbox", { name: new RegExp(`^${NEW_NOTE}`) })).toBeVisible();
      expect(screen.getByRole("button", { name: ADD })).toBeEnabled();
    },
  );

  it("the customer view offers the add form at customer level, to a rep and to the manager", async () => {
    await openCustomerNotes({}, ["rep"]);
    expect(addField()).toBeVisible();
  });

  it("the customer view offers the add form to a session holding `manager` only", async () => {
    await openCustomerNotes({}, ["manager"]);
    expect(addField()).toBeVisible();
  });

  it("A-F01: a session without `rep` is offered no add form on a visit; contrast: `rep` and `manager` is", async () => {
    await openVisit({}, "planned", ["manager"]);
    await screen.findByText("Nie ma jeszcze notatek");
    expect(addField()).toBeNull();
  });

  it("A-F01 contrast: a session holding `rep` and `manager` is offered the add form on a visit", async () => {
    await openVisit({}, "planned", ["rep", "manager"]);
    expect(await screen.findByRole("textbox", { name: new RegExp(`^${NEW_NOTE}`) })).toBeVisible();
  });
});

describe("K-07: an add sends the text once and shows the server's list", () => {
  it("a visit note is posted with the text as typed, then the list is read again", async () => {
    const saved = note({ text: "Klient zamawia 2 t nawozu.\nDostawa w marcu." });
    const { calls, user } = await openVisit({
      [`GET ${visitNotesUrl(VISIT_ID)}`]: sequence(noteList(), noteList(saved)),
      [`POST ${visitNotesUrl(VISIT_ID)}`]: { status: 201, body: saved },
    }, "cancelled");

    await user.type(await screen.findByRole("textbox", { name: /^Nowa notatka/ }), saved.text);
    await user.click(screen.getByRole("button", { name: ADD }));

    expect(await screen.findByText(ADDED)).toBeVisible();
    expect(writes(calls)).toEqual([
      { method: "POST", url: visitNotesUrl(VISIT_ID), body: { text: saved.text } },
    ]);
    await screen.findByRole("list", { name: "Notatki" });
    expect(textOfCards()).toEqual([saved.text]);
    expect(addField()).toHaveValue("");
  });

  it("a customer-level note is posted to the customer's notes", async () => {
    const saved = note({ visit_id: null, text: "Uwaga o kliencie" });
    const { calls, user } = await openCustomerNotes({
      [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: sequence(noteList(), noteList(saved)),
      [`POST ${customerNotesUrl(CUSTOMER_ID)}`]: { status: 201, body: saved },
    });

    await user.type(addField() as HTMLElement, saved.text);
    await user.click(screen.getByRole("button", { name: ADD }));

    expect(await screen.findByText(ADDED)).toBeVisible();
    expect(writes(calls)).toEqual([
      { method: "POST", url: customerNotesUrl(CUSTOMER_ID), body: { text: saved.text } },
    ]);
  });

  it("a double click on add sends one request while the first is pending", async () => {
    const pending = deferred<NoteReply>();
    const saved = note({ text: "Raz" });
    const { calls, user } = await openVisit({
      [`POST ${visitNotesUrl(VISIT_ID)}`]: () => pending.promise,
    });

    await user.type(await screen.findByRole("textbox", { name: /^Nowa notatka/ }), "Raz");
    const add = screen.getByRole("button", { name: ADD });
    await user.dblClick(add);
    await user.click(add);

    expect(writes(calls)).toHaveLength(1);
    pending.resolve({ status: 201, body: saved });
    expect(await screen.findByText(ADDED)).toBeVisible();
    expect(writes(calls)).toHaveLength(1);
  });

  it("contrast: once the first add is answered, a second submit sends a second request", async () => {
    const saved = note({ text: "Dwa razy" });
    const { calls, user } = await openVisit({
      [`POST ${visitNotesUrl(VISIT_ID)}`]: { status: 201, body: saved },
    });

    const field = await screen.findByRole("textbox", { name: /^Nowa notatka/ });
    await user.type(field, "Dwa razy");
    await user.click(screen.getByRole("button", { name: ADD }));
    await screen.findByText(ADDED);
    await user.type(field, "Dwa razy");
    await user.click(screen.getByRole("button", { name: ADD }));

    await vi.waitFor(() => {
      expect(writes(calls)).toHaveLength(2);
    });
  });

  it.each([
    ["403", NOT_PERMITTED, MESSAGES.addRefusedOnVisit],
    ["404", NOT_FOUND, MESSAGES.visitNotFound],
    ["422", TEXT_REJECTED, MESSAGES.textRejected],
    ["500", { status: 500 as const, body: { detail: "error" } }, MESSAGES.saveFailed],
  ])("a refused add answered %s shows its own message and keeps the text", async (_, reply, text) => {
    const { user } = await openVisit({ [`POST ${visitNotesUrl(VISIT_ID)}`]: reply });

    const field = await screen.findByRole("textbox", { name: /^Nowa notatka/ });
    await user.type(field, "Zostaje w polu");
    await user.click(screen.getByRole("button", { name: ADD }));

    expect(await screen.findByText(text)).toBeVisible();
    expect(refusalTexts()).toEqual([text]);
    expect(field).toHaveValue("Zostaje w polu");
    expect(screen.queryByText(ADDED)).not.toBeInTheDocument();
  });
});

describe("K-07: an edit, and a distinct message for each refused edit", () => {
  const own: Note = note({ text: "Pierwotna treść" });

  async function startEdit(reply: ReplySource, after: NoteList = { items: [own] }) {
    const opened = await openVisit({
      [`GET ${visitNotesUrl(VISIT_ID)}`]: sequence(noteList(own), { status: 200, body: after }),
      [`PUT ${noteUrl(own.id)}`]: reply,
    });
    await opened.user.click(await screen.findByRole("button", { name: EDIT }));
    const field = screen.getByRole("textbox", { name: new RegExp(`^${NOTE_TEXT}`) });
    expect(field).toHaveValue("Pierwotna treść");
    await opened.user.clear(field);
    await opened.user.type(field, "Poprawiona treść");
    await opened.user.click(screen.getByRole("button", { name: SAVE }));
    return { ...opened, field };
  }

  it("the author's edit puts the new text to the note's path and shows the server's list", async () => {
    const edited: Note = { ...own, text: "Poprawiona treść" };
    const { calls } = await startEdit({ status: 200, body: edited }, { items: [edited] });

    expect(await screen.findByText(EDITED)).toBeVisible();
    expect(writes(calls)).toEqual([
      { method: "PUT", url: noteUrl(own.id), body: { text: "Poprawiona treść" } },
    ]);
    await screen.findByRole("list", { name: "Notatki" });
    expect(textOfCards()).toEqual(["Poprawiona treść"]);
  });

  it.each([
    ["403 not permitted", NOT_PERMITTED, MESSAGES.editNotPermitted],
    ["404 not found", NOT_FOUND, MESSAGES.editNotFound],
    ["422 for the text", TEXT_REJECTED, MESSAGES.textRejected],
    ["500", { status: 500 as const, body: { detail: "error" } }, MESSAGES.saveFailed],
  ])("a refused edit answered %s shows its own message, and no other", async (_, reply, text) => {
    const { field } = await startEdit(reply);

    expect(await screen.findByText(text)).toBeVisible();
    expect(refusalTexts()).toEqual([text]);
    expect(field).toHaveValue("Poprawiona treść");
    expect(screen.queryByText(EDITED)).not.toBeInTheDocument();
  });

  it("the 422 is shown at the text field it names", async () => {
    const { field } = await startEdit(TEXT_REJECTED);

    await screen.findByText(MESSAGES.textRejected);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(field).toHaveAccessibleDescription(MESSAGES.textRejected);
  });
});

describe("K-07: note text and author name reach neither the location nor the browser's storage", () => {
  it("after an add and an edit, neither the location nor any storage holds the text or the name", async () => {
    const text = "Poufna treść notatki 4815";
    const author = "Anna Znacznik";
    const saved = note({ text, author_name: author });
    const edited: Note = { ...saved, text: `${text} po zmianie` };
    const { user } = await openVisit({
      [`GET ${visitNotesUrl(VISIT_ID)}`]: sequence(
        noteList(),
        noteList(saved),
        noteList(edited),
      ),
      [`POST ${visitNotesUrl(VISIT_ID)}`]: { status: 201, body: saved },
      [`PUT ${noteUrl(saved.id)}`]: { status: 200, body: edited },
    });

    await user.type(await screen.findByRole("textbox", { name: /^Nowa notatka/ }), text);
    await user.click(screen.getByRole("button", { name: ADD }));
    await user.click(await screen.findByRole("button", { name: EDIT }));
    const field = screen.getByRole("textbox", { name: new RegExp(`^${NOTE_TEXT}`) });
    await user.type(field, " po zmianie");
    await user.click(screen.getByRole("button", { name: SAVE }));
    await screen.findByText(EDITED);

    // The list is read again after the save; wait for that read, not only for the notice.
    expect(await screen.findByText(author)).toBeVisible();
    const stored = [window.localStorage, window.sessionStorage].flatMap((storage) =>
      Array.from({ length: storage.length }, (_, index) => {
        const key = storage.key(index) ?? "";
        return `${key}=${storage.getItem(key) ?? ""}`;
      }),
    );
    const places = [
      window.location.href,
      decodeURIComponent(window.location.href),
      JSON.stringify(window.history.state),
      ...stored,
    ];
    for (const place of places) {
      expect(place).not.toContain("Poufna");
      expect(place).not.toContain("Znacznik");
    }
    expect(window.location.pathname).toBe(VISIT_PATH);
  });
});
