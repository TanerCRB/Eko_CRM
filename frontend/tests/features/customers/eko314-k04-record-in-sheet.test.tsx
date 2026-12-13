import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import type { CustomerRecord } from "../../../src/api/customers";
import { deferred } from "../../support/customers-http";
import {
  CUSTOMERS_URL,
  FAILED,
  historyStep,
  idOf,
  listOf,
  listReads,
  log,
  mountAt,
  NO_NOTES,
  OWNER,
  ownerSelect,
  recordOf,
  REGISTER,
  rowLink,
  searchBox,
  settle,
  sheet,
  stateButton,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
  type SheetReply,
  type SheetSource,
} from "../../support/customer-sheet";
import { replace } from "../../support/customers-fields";
import { warmSheetList, warmSheetScreens } from "../../support/customers-warm";

vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-14 K-04: inside the sheet the record does what the full page did, with today's requests
// plus one list re-read per successful edit, archive or restore, carrying the list's in-memory
// term, state and owner (C-6). Escape closes only the innermost layer: the confirmation, then the
// edit form (as "Anuluj"), then the sheet (C-7).

const TERM = "Pole";
const ID = idOf(71);
const NAME = "Pole Wschodnie";
const RENAMED = "Pole Wschodnie Nowe";
const stored = recordOf(ID, NAME, { town: "Sochaczew" });
const archived: CustomerRecord = { ...stored, archived: true };
const renamed: CustomerRecord = { ...stored, name: RENAMED };
const ROW = summary(ID, NAME);
const SCOPED_LIST = `GET ${CUSTOMERS_URL}?q=${TERM}&owner=${OWNER.subject}&state=both`;
const RECORD = `${CUSTOMERS_URL}/${ID}`;

beforeAll(warmSheetScreens);
beforeAll(warmSheetList);

afterEach(() => {
  unmountApp();
});

function rep(routes: Record<string, SheetSource>, lists: Record<string, SheetSource> = { "||": listOf(ROW) }) {
  return stubSheetApp(
    ["rep"],
    lists,
    {
      [`GET ${RECORD}`]: { status: 200, body: stored },
      [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
      ...routes,
    },
  );
}

async function openFromTable(user: UserEvent, name = NAME) {
  await screen.findByRole("table", { name: "Lista klientów" });
  await user.click(rowLink(name));
  return screen.findByRole("dialog", { name });
}

async function openEdit(user: UserEvent, dialog: HTMLElement) {
  await user.click(within(dialog).getByRole("button", { name: "Edytuj dane" }));
  await within(dialog).findByRole("heading", { level: 1, name: "Edytuj klienta" });
}

function nameField(dialog: HTMLElement): HTMLElement {
  return within(dialog).getByLabelText(/^Nazwa klienta/);
}

function confirmation(): HTMLElement {
  return screen.getByRole("dialog", { name: "Zarchiwizować tego klienta?" });
}

describe("K-04: the record works inside the sheet", () => {
  it("edit: 'Anuluj' and Escape go back to the record; a second Escape closes the sheet", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = rep({});
    mountAt("/klienci");
    let dialog = await openFromTable(user);

    await openEdit(user, dialog);
    const afterOpen = calls.length;
    await user.click(within(dialog).getByRole("button", { name: "Anuluj" }));
    expect(within(dialog).getByRole("heading", { level: 1, name: NAME })).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);
    expect(calls.length).toBe(afterOpen);

    await openEdit(user, dialog);
    const afterSecondOpen = calls.length;
    await user.keyboard("{Escape}");
    expect(within(sheet(NAME)).getByRole("heading", { level: 1, name: NAME })).toBeInTheDocument();
    expect(within(sheet(NAME)).getByRole("button", { name: "Edytuj dane" })).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);
    await settle();
    expect(calls.length).toBe(afterSecondOpen);

    dialog = sheet(NAME);
    within(dialog).getByRole("button", { name: "Edytuj dane" }).focus();
    await user.keyboard("{Escape}");
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("archive: Escape and 'Wróć' close the confirmation only, with no request", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = rep({});
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    const before = calls.length;

    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    expect(within(dialog).getByRole("dialog", { name: "Zarchiwizować tego klienta?" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Zarchiwizować tego klienta?" })).toBeNull();
    expect(sheet(NAME)).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);

    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(within(confirmation()).getByRole("button", { name: "Wróć" }));
    expect(screen.queryByRole("dialog", { name: "Zarchiwizować tego klienta?" })).toBeNull();
    expect(sheet(NAME)).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);
    await settle();
    expect(calls.length).toBe(before);
  });

  it("the walk's request log: today's requests plus one list re-read with the in-memory query after each change, which empties the selection", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = stubSheetApp(
      ["manager"],
      {
        "||": listOf(ROW),
        [`${TERM}||`]: listOf(ROW),
        [`${TERM}||both`]: listOf(ROW),
        [`${TERM}|${OWNER.subject}|both`]: listOf(ROW),
      },
      {
        [`GET ${RECORD}`]: { status: 200, body: stored },
        [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
        [`PUT ${RECORD}`]: { status: 200, body: renamed },
        [`POST ${RECORD}/archive`]: { status: 200, body: { ...renamed, archived: true } },
        [`POST ${RECORD}/restore`]: { status: 200, body: renamed },
        [`GET ${RECORD}/notes`]: NO_NOTES,
      },
    );
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    await user.type(searchBox(), `${TERM}{Enter}`);
    await user.click(stateButton("Wszyscy"));
    await within(ownerSelect()).findByRole("option", { name: OWNER.name });
    await user.selectOptions(ownerSelect(), OWNER.subject);
    await waitFor(() => {
      expect(listReads(calls).at(-1)).toBe(SCOPED_LIST);
    });
    const tick = async (name: string) => {
      const box = await screen.findByRole("checkbox", { name: `Zaznacz: ${name}` });
      await user.click(box);
      expect(box).toBeChecked();
    };
    await screen.findByRole("link", { name: NAME });
    await tick(NAME);
    const start = calls.length;

    const dialog = await openFromTable(user);
    await openEdit(user, dialog);
    await replace(user, nameField(dialog), RENAMED);
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    expect(await within(sheet(RENAMED)).findByText("Zapisano zmiany.")).toBeInTheDocument();
    expect(within(sheet(RENAMED)).getByRole("heading", { level: 1, name: RENAMED })).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);
    expect(await screen.findByRole("checkbox", { name: `Zaznacz: ${NAME}` })).not.toBeChecked();
    await tick(NAME);

    await user.click(within(sheet(RENAMED)).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(within(confirmation()).getByRole("button", { name: "Archiwizuj klienta" }));
    const restore = await within(sheet(RENAMED)).findByRole("button", { name: "Przywróć klienta" });
    expect(within(sheet(RENAMED)).getByText("Klient zarchiwizowany")).toBeInTheDocument();
    expect(await screen.findByRole("checkbox", { name: `Zaznacz: ${NAME}` })).not.toBeChecked();
    await tick(NAME);

    await user.click(restore);
    expect(await within(sheet(RENAMED)).findByRole("button", { name: "Archiwizuj klienta" })).toBeInTheDocument();
    expect(await screen.findByRole("checkbox", { name: `Zaznacz: ${NAME}` })).not.toBeChecked();

    await user.click(within(sheet(RENAMED)).getByRole("button", { name: "Pokaż notatki" }));
    expect(await within(sheet(RENAMED)).findByRole("button", { name: "Ukryj notatki" })).toBeInTheDocument();
    await settle();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);

    expect(log(calls.slice(start))).toEqual([
      `GET ${RECORD}`,
      `GET ${VOIVODESHIPS_URL}`,
      `PUT ${RECORD}`,
      SCOPED_LIST,
      `POST ${RECORD}/archive`,
      SCOPED_LIST,
      `POST ${RECORD}/restore`,
      SCOPED_LIST,
      `GET ${RECORD}/notes`,
    ]);
  });

  it("close during edit: the close button discards the typed values, and Back reopens the record, not the form", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = rep({});
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await openEdit(user, dialog);
    await replace(user, nameField(dialog), "Wpisane i porzucone");

    await user.click(within(dialog).getByRole("button", { name: "Zamknij kartę klienta" }));
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();

    await historyStep("back");
    const reopened = await screen.findByRole("dialog", { name: NAME });
    expect(await within(reopened).findByRole("heading", { level: 1, name: NAME })).toBeInTheDocument();
    expect(within(reopened).queryByRole("button", { name: "Zapisz zmiany" })).toBeNull();
    expect(screen.queryByDisplayValue("Wpisane i porzucone")).toBeNull();
    expect(log(calls).filter((entry) => entry.startsWith("PUT"))).toEqual([]);
  });

  it("close during edit: a PUT already sent that answers 200 after the close re-reads the list once, and shows nothing", async () => {
    const user = userEvent.setup({ delay: null });
    const held = deferred<SheetReply>();
    const { calls } = rep(
      { [`PUT ${RECORD}`]: () => held.promise },
    );
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await openEdit(user, dialog);
    await replace(user, nameField(dialog), RENAMED);
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    await waitFor(() => {
      expect(log(calls)).toContain(`PUT ${RECORD}`);
    });
    await user.click(within(dialog).getByRole("button", { name: "Zamknij kartę klienta" }));
    expect(window.location.pathname).toBe("/klienci");
    const listed = listReads(calls).length;

    held.resolve({ status: 200, body: renamed });
    await settle();
    expect(listReads(calls)).toEqual([...listReads(calls).slice(0, listed), `GET ${CUSTOMERS_URL}`]);
    expect(listReads(calls)).toHaveLength(listed + 1);
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText("Zapisano zmiany.")).toBeNull();
  });

  it("contrast: a PUT answered 422 and a refused archive send no list re-read; the refusal shows in the sheet", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = rep({
      [`PUT ${RECORD}`]: { status: 422, body: { detail: [{ loc: ["body", "name"], msg: "too long", type: "string_too_long" }] } },
      [`POST ${RECORD}/archive`]: FAILED,
    });
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    const listed = listReads(calls).length;

    await openEdit(user, dialog);
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    expect(await within(dialog).findByText("Nie zapisano klienta. Popraw zaznaczone pola.")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Anuluj" }));

    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(within(confirmation()).getByRole("button", { name: "Archiwizuj klienta" }));
    expect(
      await within(dialog).findByText("Nie udało się zarchiwizować klienta. Spróbuj ponownie."),
    ).toBeInTheDocument();
    await settle();
    expect(listReads(calls)).toHaveLength(listed);
  });

  it("edges: archiving with 'Aktywni' pressed re-reads the list, whose answer drops the row, while the sheet shows the archived record", async () => {
    const user = userEvent.setup({ delay: null });
    let answers = 0;
    const { calls } = rep(
      { [`POST ${RECORD}/archive`]: { status: 200, body: archived } },
      {
        "||": () => {
          answers += 1;
          return Promise.resolve(answers === 1 ? listOf(ROW) : listOf());
        },
        // EKO-3-10: an empty default answer asks whether anything is archived in scope.
        "||archived": listOf(summary(ID, NAME, true)),
      },
    );
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(within(confirmation()).getByRole("button", { name: "Archiwizuj klienta" }));
    expect(await within(dialog).findByRole("button", { name: "Przywróć klienta" })).toBeInTheDocument();
    await settle();
    expect(listReads(calls)).toEqual([
      `GET ${CUSTOMERS_URL}`,
      `GET ${CUSTOMERS_URL}`,
      `GET ${CUSTOMERS_URL}?state=archived`,
    ]);
    expect(screen.queryByRole("link", { name: NAME })).toBeNull();
    expect(sheet(NAME)).toBeInTheDocument();
  });
});
