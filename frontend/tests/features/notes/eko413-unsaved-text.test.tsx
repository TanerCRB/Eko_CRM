import { act, screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import type { Note } from "../../../src/api/notes";
import {
  CUSTOMERS_URL,
  historyStep,
  idOf,
  listOf,
  log,
  mountAt,
  recordOf,
  REGISTER,
  rowLink,
  settle,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-4-13 (#349): typed note text on the customer's sheet survives "Ukryj notatki" and "Edytuj
// klienta", and a move away asks before dropping it. Every answer stubbed, synthetic values only.

const ID = idOf(413);
const NAME = "Gospodarstwo Niezapisane";
const PATH = `/klienci/${ID}`;
const NOTES = `${CUSTOMERS_URL}/${ID}/notes`;
const NOTE: Note = {
  id: "3e140000-0000-4000-8000-0000000004f1",
  customer_id: ID,
  visit_id: null,
  text: "Rozmowa o nawozach.",
  created_at: "2026-11-02T09:30:00Z",
  by_manager: false,
  author_name: "Ewa Arkusz",
  authored_by_caller: true,
};
const ACTIONS = `/api/notes/${NOTE.id}/actions`;
const SERVER_TEXT = "Treść zapisana przez serwer.";
const TYPED = "Wpisane i niezapisane";
const PROMPT = "Masz niezapisaną notatkę";
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

async function openNotes() {
  const user = userEvent.setup({ delay: null });
  let saved = false;
  const { calls } = stubSheetApp(["rep"], { "||": listOf(summary(ID, NAME)) }, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${NOTES}`]: () =>
      Promise.resolve({
        status: 200,
        body: { items: saved ? [{ ...NOTE, text: SERVER_TEXT }] : [NOTE] },
      }),
    [`PUT /api/notes/${NOTE.id}`]: () => {
      saved = true;
      return Promise.resolve({ status: 200, body: { ...NOTE, text: SERVER_TEXT } } as never);
    },
    [`GET ${ACTIONS}`]: { status: 200, body: { items: [] } },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
  });
  mountAt("/klienci");
  await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
  await user.click(rowLink(NAME));
  const dialog = await screen.findByRole("dialog", { name: NAME });
  await user.click(within(dialog).getByRole("button", { name: "Pokaż notatki" }));
  await within(dialog).findByText(NOTE.text);
  return { user, calls, dialog };
}

const addField = () => screen.getByRole("textbox", { name: /Nowa notatka/ });
const editField = () => screen.getByRole("textbox", { name: /Treść notatki/ });
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const prompt = () => screen.queryByRole("dialog", { name: PROMPT });

async function typeAdd(user: UserEvent) {
  await user.click(addField());
  await user.paste(TYPED);
}

async function typeEdit(user: UserEvent) {
  await user.click(button(/^Edytuj notatkę z /));
  await user.clear(editField());
  await user.click(editField());
  await user.paste(TYPED);
}

function reloadWarns(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

describe.each([
  ["the add form", typeAdd, addField],
  ["a note's edit", typeEdit, editField],
] as const)("text typed in %s", (_, type, field) => {
  it("survives hiding and showing the notes", async () => {
    const { user } = await openNotes();
    await type(user);

    await user.click(button("Ukryj notatki"));
    expect(screen.queryByRole("textbox", { name: /notat/i })).toBeNull();
    await user.click(button("Pokaż notatki"));

    expect(field()).toHaveValue(TYPED);
  });

  it("survives opening and cancelling the customer's edit form", async () => {
    const { user } = await openNotes();
    await type(user);

    await user.click(button("Edytuj dane"));
    expect(screen.queryByRole("textbox", { name: /Nowa notatka/ })).toBeNull();
    await user.click(button("Anuluj"));

    expect(field()).toHaveValue(TYPED);
  });

  it("closing the sheet asks; staying keeps the text, leaving drops it", async () => {
    const { user } = await openNotes();
    await type(user);

    await user.click(button("Zamknij kartę klienta"));
    expect(prompt()).toBeInTheDocument();
    expect(window.location.pathname).toBe(PATH);
    await user.click(button("Zostań"));
    expect(prompt()).toBeNull();
    expect(field()).toHaveValue(TYPED);

    await user.click(button("Zamknij kartę klienta"));
    await user.click(button("Odrzuć tekst i wyjdź"));
    expect(prompt()).toBeNull();
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByDisplayValue(TYPED)).toBeNull();
    expect(reloadWarns()).toBe(false);
  });

  it("Back asks and stays on the customer; leaving then goes to the list Back meant", async () => {
    const { user } = await openNotes();
    await type(user);

    await historyStep("back");
    expect(prompt()).toBeInTheDocument();
    expect(window.location.pathname).toBe(PATH);
    await user.click(button("Zostań"));
    expect(field()).toHaveValue(TYPED);

    await historyStep("back");
    await user.click(button("Odrzuć tekst i wyjdź"));
    await settle();
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("a reload warns, also while the notes are hidden", async () => {
    const { user } = await openNotes();
    expect(reloadWarns()).toBe(false);
    await type(user);
    expect(reloadWarns()).toBe(true);

    await user.click(button("Ukryj notatki"));
    expect(reloadWarns()).toBe(true);
  });
});

describe("#349 contrasts and edges", () => {
  it("showing the notes again reads an open follow-up list again and drops the old notice", async () => {
    const { user, calls } = await openNotes();
    await user.click(button(/^Pokaż zadania z notatki z /));
    await typeEdit(user);
    await user.click(button("Zapisz notatkę"));
    expect(await screen.findByText("Zmiany w notatce zapisane.")).toBeVisible();
    const reads = () => log(calls).filter((entry) => entry === `GET ${ACTIONS}`).length;
    expect(reads()).toBe(1);

    await user.click(button("Ukryj notatki"));
    await user.click(button("Pokaż notatki"));
    await settle();

    expect(reads()).toBe(2);
    expect(screen.queryByText("Zmiany w notatce zapisane.")).toBeNull();
  });

  it("an edit opened and left unchanged asks nothing", async () => {
    const { user } = await openNotes();
    await user.click(button(/^Edytuj notatkę z /));

    expect(reloadWarns()).toBe(false);
    await user.click(button("Zamknij kartę klienta"));

    expect(prompt()).toBeNull();
    expect(window.location.pathname).toBe("/klienci");
  });

  it("a saved edit shows the server's text and asks nothing", async () => {
    const { user } = await openNotes();
    await typeEdit(user);
    await user.click(button("Zapisz notatkę"));
    expect(await screen.findByText(SERVER_TEXT)).toBeVisible();

    await user.click(button("Zamknij kartę klienta"));

    expect(prompt()).toBeNull();
    expect(window.location.pathname).toBe("/klienci");
  });

  it("Escape in the customer's edit form closes that form, not blocked by hidden note text", async () => {
    const { user } = await openNotes();
    await typeAdd(user);
    await user.click(button("Edytuj dane"));

    await user.keyboard("{Escape}");

    expect(button("Edytuj dane")).toBeVisible();
    expect(prompt()).toBeNull();
    expect(addField()).toHaveValue(TYPED);
  });

  it("Escape with typed text in hidden notes asks, and Escape in the question stays", async () => {
    const { user } = await openNotes();
    await typeAdd(user);
    await user.click(button("Ukryj notatki"));

    await user.keyboard("{Escape}");
    expect(prompt()).toBeInTheDocument();
    await user.keyboard("{Escape}");

    expect(prompt()).toBeNull();
    expect(window.location.pathname).toBe(PATH);
    await user.click(button("Pokaż notatki"));
    expect(addField()).toHaveValue(TYPED);
  });

  it("showing the notes again reads them again", async () => {
    const { user, calls } = await openNotes();
    const reads = () => log(calls).filter((entry) => entry === `GET ${NOTES}`).length;
    expect(reads()).toBe(1);

    await user.click(button("Ukryj notatki"));
    expect(reads()).toBe(1);
    await user.click(button("Pokaż notatki"));
    await settle();

    expect(reads()).toBe(2);
  });

  it("the typed text reaches neither the location, the history state nor the question", async () => {
    const { user } = await openNotes();
    await typeAdd(user);
    await historyStep("back");

    expect(window.location.href).not.toContain(encodeURIComponent(TYPED));
    expect(JSON.stringify(window.history.state)).not.toContain(TYPED);
    expect(prompt()).not.toHaveTextContent(TYPED);
  });

  it("a waived forced close does not silence a later question", async () => {
    const { user, dialog } = await openNotes();
    await typeAdd(user);
    act(() => {
      dialog.dispatchEvent(new Event("cancel", { cancelable: false }));
    });
    await settle();
    expect(window.location.pathname).toBe("/klienci");

    await user.click(rowLink(NAME));
    await user.click(await screen.findByRole("button", { name: "Pokaż notatki" }));
    await screen.findByText(NOTE.text);
    await typeAdd(user);
    await user.click(button("Zamknij kartę klienta"));

    expect(prompt()).toBeInTheDocument();
  });
});
