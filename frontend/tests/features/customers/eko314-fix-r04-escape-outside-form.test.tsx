import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import type { Note } from "../../../src/api/notes";
import {
  CUSTOMERS_URL,
  idOf,
  listOf,
  mountAt,
  recordOf,
  REGISTER,
  rowLink,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
} from "../../support/customer-sheet";
import { enter } from "../../support/customers-fields";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 fix round 2, R-04 / human decision D-6: a keyboard Escape that no form handled (focus
// elsewhere in the sheet, or on the page body) asks the sheet's registered forms as a close request
// with no key does under D-5: while any note or follow-up form holds typed text the sheet stays and
// no text is discarded; with none holding text, Escape closes the sheet and pushes /klienci (C-8).

const ID = idOf(191);
const NAME = "Pole Poza Formularzem";
const NOTE_ID = "3e140000-0000-4000-8000-0000000001f4";
const NOTE: Note = {
  id: NOTE_ID,
  customer_id: ID,
  visit_id: null,
  text: "Rozmowa o siewie.",
  created_at: "2026-11-03T10:15:00Z",
  by_manager: false,
  author_name: "Ewa Arkusz",
  authored_by_caller: true,
};
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep() {
  return stubSheetApp(["rep"], { "||": listOf(summary(ID, NAME)) }, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${CUSTOMERS_URL}/${ID}/notes`]: { status: 200, body: { items: [NOTE] } },
    [`GET /api/notes/${NOTE_ID}/actions`]: { status: 200, body: { items: [] } },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
  });
}

async function openNotes(user: UserEvent): Promise<HTMLElement> {
  await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
  await user.click(rowLink(NAME));
  const dialog = await screen.findByRole("dialog", { name: NAME });
  await user.click(within(dialog).getByRole("button", { name: "Pokaż notatki" }));
  await within(dialog).findByText(NOTE.text);
  return dialog;
}

// A keyboard Escape as a browser delivers it to a modal dialog: the keydown on the focused element
// (the body when nothing is focused), then, unless the page prevented it, a cancellable `cancel`
// on the dialog within the same task.
function pressEscape(dialog: HTMLElement) {
  act(() => {
    const target = document.activeElement ?? document.body;
    const notPrevented = fireEvent.keyDown(target, { key: "Escape" });
    if (notPrevented && dialog.isConnected) {
      dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
    }
  });
}

async function tabOutOf(user: UserEvent, form: HTMLElement, dialog: HTMLElement) {
  for (let presses = 0; presses < 10 && form.contains(document.activeElement); presses += 1) {
    await user.tab();
  }
  expect(form.contains(document.activeElement)).toBe(false);
  expect(dialog.contains(document.activeElement)).toBe(true);
}

function blurToBody() {
  act(() => {
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
  });
  expect(document.activeElement).toBe(document.body);
}

function expectSheetOpen() {
  expect(screen.getByRole("dialog", { name: NAME })).toBeInTheDocument();
  expect(window.location.pathname).toBe(`/klienci/${ID}`);
}

function addField(dialog: HTMLElement): HTMLElement {
  return within(dialog).getByRole("textbox", { name: /Nowa notatka/ });
}

describe("R-04 / D-6: Escape outside the form while a note or follow-up form holds typed text", () => {
  it("typed note, Tab out of the add form to another control in the sheet, Escape: the sheet stays and the text stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    const field = addField(dialog);
    await enter(user, field, "Notatka z wizyty");
    const form = field.closest("form");
    expect(form).not.toBeNull();
    await tabOutOf(user, form ?? dialog, dialog);

    pressEscape(dialog);

    expectSheetOpen();
    expect(addField(dialog)).toHaveValue("Notatka z wizyty");
  });

  it("typed note, click on plain text so focus is on the body, Escape: the sheet stays and the text stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await enter(user, addField(dialog), "Druga notatka");
    await user.click(within(dialog).getByText(NOTE.text));
    blurToBody();

    pressEscape(dialog);

    expectSheetOpen();
    expect(addField(dialog)).toHaveValue("Druga notatka");
  });

  it("typed note and an open note edit: the first Escape cancels the edit, a second Escape keeps the sheet and the typed note", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await enter(user, addField(dialog), "Trzecia notatka");
    await user.click(within(dialog).getByRole("button", { name: /^Edytuj notatkę z / }));
    await user.type(within(dialog).getByRole("textbox", { name: /Treść notatki/ }), " Dopisane.");

    pressEscape(dialog);
    expectSheetOpen();
    expect(within(dialog).queryByRole("textbox", { name: /Treść notatki/ })).toBeNull();

    pressEscape(dialog);

    expectSheetOpen();
    expect(addField(dialog)).toHaveValue("Trzecia notatka");
  });

  it("typed follow-up description, Tab out of the follow-up form, Escape: the sheet stays and the description stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Pokaż zadania z notatki z / }));
    const field = await within(dialog).findByRole("textbox", { name: /Nowe zadanie/ });
    await enter(user, field, "Oddzwonić we wtorek");
    const form = field.closest("form");
    expect(form).not.toBeNull();
    await tabOutOf(user, form ?? dialog, dialog);

    pressEscape(dialog);

    expectSheetOpen();
    expect(within(dialog).getByRole("textbox", { name: /Nowe zadanie/ })).toHaveValue("Oddzwonić we wtorek");
  });
});

describe("R-04 / D-6 contrast: no form holds typed text, Escape outside a form closes the sheet (C-8)", () => {
  it("focus on the body: Escape closes the sheet and pushes /klienci", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    const entries = window.history.length;
    blurToBody();

    pressEscape(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries + 1);
  });

  it("focus on a control in the sheet outside any form: Escape closes the sheet and pushes /klienci", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    const entries = window.history.length;
    act(() => {
      within(dialog).getByRole("button", { name: "Ukryj notatki" }).focus();
    });

    pressEscape(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries + 1);
  });
});
