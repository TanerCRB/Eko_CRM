import { act, screen, within } from "@testing-library/react";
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

// EKO-3-14 fix round 1, R-02 / human decision D-3: the note add form, the note edit form and the
// follow-up form are layers inside the sheet. Escape there neither closes the sheet nor discards
// typed text: in a note edit form it acts as that form's "Anuluj"; in an add form holding typed
// text the sheet ignores it; an empty add form does not hold the sheet open.

const ID = idOf(151);
const NAME = "Gospodarstwo Notatkowe";
const NOTE_ID = "3e140000-0000-4000-8000-0000000001f1";
const NOTE: Note = {
  id: NOTE_ID,
  customer_id: ID,
  visit_id: null,
  text: "Rozmowa o nawozach.",
  created_at: "2026-11-02T09:30:00Z",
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

function expectSheetOpen() {
  expect(screen.getByRole("dialog", { name: NAME })).toBeInTheDocument();
  expect(window.location.pathname).toBe(`/klienci/${ID}`);
}

describe("R-02 / D-3: Escape inside the sheet's note and follow-up forms", () => {
  it("in the note add form holding typed text, Escape is ignored: the sheet stays and the text stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    const field = within(dialog).getByRole("textbox", { name: /Nowa notatka/ });
    await enter(user, field, "Trzy linie o wizycie");

    await user.keyboard("{Escape}");

    expectSheetOpen();
    expect(within(dialog).getByRole("textbox", { name: /Nowa notatka/ })).toHaveValue("Trzy linie o wizycie");
  });

  it("contrast: in an empty note add form, Escape closes the sheet", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("textbox", { name: /Nowa notatka/ }));

    await user.keyboard("{Escape}");

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("in a note edit form, Escape acts as its 'Anuluj': the edit closes, the note's stored text shows, the sheet stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Edytuj notatkę z / }));
    const field = within(dialog).getByRole("textbox", { name: /Treść notatki/ });
    await user.type(field, " Dopisane.");

    await user.keyboard("{Escape}");

    expectSheetOpen();
    expect(within(dialog).queryByRole("textbox", { name: /Treść notatki/ })).toBeNull();
    expect(within(dialog).getByText(NOTE.text)).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: /^Edytuj notatkę z / })).toBeInTheDocument();
  });

  it("in the follow-up form holding a typed description, Escape is ignored: the sheet stays and the text stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Pokaż zadania z notatki z / }));
    const field = await within(dialog).findByRole("textbox", { name: /Nowe zadanie/ });
    await enter(user, field, "Zadzwonić w piątek");

    await user.keyboard("{Escape}");

    expectSheetOpen();
    expect(within(dialog).getByRole("textbox", { name: /Nowe zadanie/ })).toHaveValue("Zadzwonić w piątek");
  });

  it("in the follow-up form holding only a typed due day, Escape is ignored: the sheet stays and the day stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Pokaż zadania z notatki z / }));
    await within(dialog).findByRole("textbox", { name: /Nowe zadanie/ });
    const day = within(dialog).getByLabelText("Termin");
    await user.type(day, "2026-12-18");

    await user.keyboard("{Escape}");

    expectSheetOpen();
    expect(within(dialog).getByLabelText("Termin")).toHaveValue("2026-12-18");
  });

  it("contrast: in an empty follow-up form, Escape closes the sheet", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Pokaż zadania z notatki z / }));
    await user.click(await within(dialog).findByRole("textbox", { name: /Nowe zadanie/ }));

    await user.keyboard("{Escape}");

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

// EKO-3-14 decision D-5: the browser's close request with no key (Android's Back) is treated as
// Escape in those layers while it can be cancelled; one that cannot be cancelled closes the sheet
// as D-2 says.
function closeRequest(dialog: HTMLElement, cancelable = true): boolean {
  const event = new Event("cancel", { cancelable });
  act(() => {
    dialog.dispatchEvent(event);
  });
  return event.defaultPrevented;
}

// Resolves on the next popstate, or after a second without one, so a close that does not go back
// fails on the assertions after it rather than hanging the test.
async function closeRequestAndSettle(dialog: HTMLElement, cancelable = true): Promise<boolean> {
  const moved = new Promise<void>((done) => {
    const timer = setTimeout(done, 1_000);
    window.addEventListener(
      "popstate",
      () => {
        clearTimeout(timer);
        done();
      },
      { once: true },
    );
  });
  const prevented = closeRequest(dialog, cancelable);
  await act(async () => {
    await moved;
  });
  return prevented;
}

describe("D-5: a close request with no key inside the sheet's note and follow-up forms", () => {
  it("note add form holding typed text: the sheet stays, the text stays, the request is prevented", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await enter(user, within(dialog).getByRole("textbox", { name: /Nowa notatka/ }), "Notatka z pola");

    const prevented = await closeRequestAndSettle(dialog);

    expect(prevented).toBe(true);
    expectSheetOpen();
    expect(within(dialog).getByRole("textbox", { name: /Nowa notatka/ })).toHaveValue("Notatka z pola");
  });

  it("note edit form: acts as its 'Anuluj': the edit closes, the stored text shows, the sheet stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Edytuj notatkę z / }));
    await user.type(within(dialog).getByRole("textbox", { name: /Treść notatki/ }), " Dopisane.");

    const prevented = await closeRequestAndSettle(dialog);

    expect(prevented).toBe(true);
    expectSheetOpen();
    expect(within(dialog).queryByRole("textbox", { name: /Treść notatki/ })).toBeNull();
    expect(within(dialog).getByText(NOTE.text)).toBeInTheDocument();
  });

  it("note edit form open with focus outside it: the sheet stays and the edit with its text stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Edytuj notatkę z / }));
    await user.type(within(dialog).getByRole("textbox", { name: /Treść notatki/ }), " Dopisane.");
    act(() => {
      within(dialog).getByRole("button", { name: "Ukryj notatki" }).focus();
    });

    const prevented = await closeRequestAndSettle(dialog);

    expect(prevented).toBe(true);
    expectSheetOpen();
    expect(within(dialog).getByRole("textbox", { name: /Treść notatki/ })).toHaveValue(`${NOTE.text} Dopisane.`);
  });

  it("follow-up form holding a typed description: the sheet stays and the text stays", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Pokaż zadania z notatki z / }));
    await enter(user, await within(dialog).findByRole("textbox", { name: /Nowe zadanie/ }), "Oddzwonić");

    const prevented = await closeRequestAndSettle(dialog);

    expect(prevented).toBe(true);
    expectSheetOpen();
    expect(within(dialog).getByRole("textbox", { name: /Nowe zadanie/ })).toHaveValue("Oddzwonić");
  });

  it("contrast: with the notes open and every form empty, the close request closes the sheet back to the list", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await user.click(within(dialog).getByRole("button", { name: /^Pokaż zadania z notatki z / }));
    await within(dialog).findByRole("textbox", { name: /Nowe zadanie/ });

    await closeRequestAndSettle(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("contrast: a close request that cannot be cancelled closes the sheet even over typed text (D-2)", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openNotes(user);
    await enter(user, within(dialog).getByRole("textbox", { name: /Nowa notatka/ }), "Notatka z pola");

    await closeRequestAndSettle(dialog, false);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
