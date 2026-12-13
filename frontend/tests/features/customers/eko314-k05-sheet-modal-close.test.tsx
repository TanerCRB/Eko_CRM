import { screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { deferred } from "../../support/customers-http";
import {
  CUSTOMERS_URL,
  FAILED,
  historyStep,
  idOf,
  listOf,
  mountAt,
  NOT_FOUND,
  recordOf,
  REGISTER,
  rowLink,
  stateButton,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
  type SheetReply,
  type SheetSource,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 K-05: the sheet is a named modal dialog (showModal); focus enters it on open; the close
// button, Escape and Back close it and put focus on the customer's table link, found by its id,
// or on the "Klienci" heading when the customer is not a row, never on <body>. The containment of
// focus itself is the browser's and is proven by the runtime test.

const ID = idOf(81);
const NAME = "Sad Żurawiński";
const ROW = summary(ID, NAME);
const CLOSE = "Zamknij kartę klienta";

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep(routes: Record<string, SheetSource> = {}, lists: Record<string, SheetSource> = { "||": listOf(ROW) }) {
  return stubSheetApp(["rep"], lists, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
    ...routes,
  });
}

async function openFromTable(user: UserEvent, name = NAME, position = 0) {
  await screen.findByRole("table", { name: "Lista klientów" });
  await user.click(rowLink(name, position));
  return screen.findByRole("dialog", { name });
}

function expectFocusOnLink(id: string) {
  const active = document.activeElement;
  expect(active).toBeInstanceOf(HTMLAnchorElement);
  expect(active?.getAttribute("href")).toBe(`/klienci/${id}`);
  expect(screen.getByRole("table", { name: "Lista klientów" })).toContainElement(
    active instanceof HTMLElement ? active : null,
  );
}

describe("K-05: the sheet is a named modal and closing returns focus", () => {
  it("opens with showModal on the sheet element, named after the customer as its level-1 heading, with focus inside", async () => {
    const user = userEvent.setup({ delay: null });
    const showModal = vi.spyOn(HTMLDialogElement.prototype, "showModal");
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);

    expect(dialog.tagName).toBe("DIALOG");
    expect(showModal.mock.contexts).toContain(dialog);
    const heading = within(dialog).getByRole("heading", { level: 1 });
    expect(heading.textContent).toBe(NAME);
    expect(dialog).toHaveAccessibleName(NAME);
    expect(dialog).toContainElement(document.activeElement instanceof HTMLElement ? document.activeElement : null);
    expect(within(dialog).getByRole("button", { name: CLOSE })).toBeInTheDocument();
  });

  it("is named 'Karta klienta' and has the close button while loading, not found and failed", async () => {
    const user = userEvent.setup({ delay: null });
    const held = deferred<SheetReply>();
    rep({ [`GET ${CUSTOMERS_URL}/${ID}`]: () => held.promise });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    await user.click(rowLink(NAME));
    const loading = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(within(loading).getByRole("button", { name: CLOSE })).toBeInTheDocument();
    expect(loading).toContainElement(document.activeElement instanceof HTMLElement ? document.activeElement : null);
    held.resolve(NOT_FOUND);
    const missing = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(missing).findByText("Nie znaleziono klienta.")).toBeInTheDocument();
    expect(within(missing).getByRole("button", { name: CLOSE })).toBeInTheDocument();
    expect(missing).not.toHaveAccessibleName(NAME);
    unmountApp();

    rep({ [`GET ${CUSTOMERS_URL}/${ID}`]: FAILED });
    mountAt(`/klienci/${ID}`);
    const failed = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(failed).findByText("Nie udało się wczytać klienta.")).toBeInTheDocument();
    expect(within(failed).getByRole("button", { name: CLOSE })).toBeInTheDocument();
  });

  it("the close button, Escape and Back each close it with focus on the table link for the shown id", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");

    const dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expectFocusOnLink(ID);

    const again = await openFromTable(user);
    expect(again).toContainElement(document.activeElement instanceof HTMLElement ? document.activeElement : null);
    await user.keyboard("{Escape}");
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expectFocusOnLink(ID);

    await openFromTable(user);
    await historyStep("back");
    expect(screen.queryByRole("dialog")).toBeNull();
    expectFocusOnLink(ID);
  });

  it("twins: closing the second 'Łąki' focuses the second's link", async () => {
    const user = userEvent.setup({ delay: null });
    const first = summary(idOf(82), "Łąki");
    const second = summary(idOf(83), "Łąki");
    rep(
      {
        [`GET ${CUSTOMERS_URL}/${first.id}`]: { status: 200, body: recordOf(first.id, first.name) },
        [`GET ${CUSTOMERS_URL}/${second.id}`]: { status: 200, body: recordOf(second.id, second.name) },
      },
      { "||": listOf(first, second) },
    );
    mountAt("/klienci");
    const dialog = await openFromTable(user, "Łąki", 1);
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expectFocusOnLink(second.id);
  });

  it("a direct visit to a listed customer closes onto its link; to an unlisted one, onto the 'Klienci' heading", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt(`/klienci/${ID}`);
    await screen.findByRole("table", { name: "Lista klientów" });
    let dialog = await screen.findByRole("dialog", { name: NAME });
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expectFocusOnLink(ID);
    unmountApp();

    const unlisted = idOf(89);
    rep({ [`GET ${CUSTOMERS_URL}/${unlisted}`]: { status: 200, body: recordOf(unlisted, "Spoza listy") } });
    mountAt(`/klienci/${unlisted}`);
    await screen.findByRole("table", { name: "Lista klientów" });
    dialog = await screen.findByRole("dialog", { name: "Spoza listy" });
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Klienci" }));
  });

  it("contrast: an archive under 'Wszyscy' keeps the row and focus returns to it; under 'Aktywni' the row leaves and focus goes to 'Klienci'", async () => {
    const user = userEvent.setup({ delay: null });
    const archive = { [`POST ${CUSTOMERS_URL}/${ID}/archive`]: { status: 200, body: recordOf(ID, NAME, { archived: true }) } } as const;

    let both = 0;
    rep(archive, {
      "||": listOf(ROW),
      "||both": () => {
        both += 1;
        return Promise.resolve(listOf(summary(ID, NAME, both > 1)));
      },
    });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    await user.click(stateButton("Wszyscy"));
    let dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(
      within(screen.getByRole("dialog", { name: "Zarchiwizować tego klienta?" })).getByRole("button", {
        name: "Archiwizuj klienta",
      }),
    );
    await within(dialog).findByRole("button", { name: "Przywróć klienta" });
    expect(await screen.findByText("Zarchiwizowany")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expectFocusOnLink(ID);
    unmountApp();

    let answers = 0;
    rep(archive, {
      "||": () => {
        answers += 1;
        return Promise.resolve(answers === 1 ? listOf(ROW) : listOf());
      },
      "||archived": listOf(summary(ID, NAME, true)),
    });
    mountAt("/klienci");
    dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(
      within(screen.getByRole("dialog", { name: "Zarchiwizować tego klienta?" })).getByRole("button", {
        name: "Archiwizuj klienta",
      }),
    );
    await within(dialog).findByRole("button", { name: "Przywróć klienta" });
    expect(await screen.findByText("Brak aktywnych klientów")).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Klienci" }));
  });
});
