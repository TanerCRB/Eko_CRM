import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { deferred } from "../../support/customers-http";
import {
  CUSTOMERS_URL,
  idOf,
  listOf,
  mountAt,
  recordOf,
  REGISTER,
  rowLink,
  searchBox,
  settle,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
  type SheetReply,
  type SheetSource,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 fix round 1, R-03 / human decision D-4: when the sheet closes while the list read or
// re-read is still loading, the focus target is held until the list answers; then focus goes to
// that customer's table link if the customer is a row, otherwise to the "Klienci" heading.

const ID = idOf(161);
const NAME = "Rola Czekająca";
const OTHER = summary(idOf(162), "Inny Klient");
const RECORD = `${CUSTOMERS_URL}/${ID}`;
const CLOSE = "Zamknij kartę klienta";
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep(lists: Record<string, SheetSource>, routes: Record<string, SheetSource> = {}) {
  return stubSheetApp(["rep"], lists, {
    [`GET ${RECORD}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
    ...routes,
  });
}

function heading(): HTMLElement {
  return screen.getByRole("heading", { level: 1, name: "Klienci" });
}

describe("R-03 / D-4: a close while the list is loading holds focus for the list's answer", () => {
  it("direct visit, closed before the list answers: once it answers with the customer, focus goes to the customer's table link", async () => {
    const user = userEvent.setup({ delay: null });
    const held = deferred<SheetReply>();
    rep({ "||": () => held.promise });
    mountAt(`/klienci/${ID}`);
    const dialog = await screen.findByRole("dialog", { name: NAME }, { timeout: LOAD_MS });

    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expect(screen.queryByRole("dialog")).toBeNull();
    held.resolve(listOf(OTHER, summary(ID, NAME)));
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();

    expect(document.activeElement).toBe(rowLink(NAME));
  });

  it("direct visit, closed before the list answers: once it answers without the customer, focus goes to the 'Klienci' heading", async () => {
    const user = userEvent.setup({ delay: null });
    const held = deferred<SheetReply>();
    rep({ "||": () => held.promise });
    mountAt(`/klienci/${ID}`);
    const dialog = await screen.findByRole("dialog", { name: NAME }, { timeout: LOAD_MS });

    await user.keyboard("{Escape}");
    expect(within(document.body).queryByRole("dialog")).toBeNull();
    held.resolve(listOf(OTHER));
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();

    expect(dialog.isConnected).toBe(false);
    expect(document.activeElement).toBe(heading());
  });

  it("re-read after an archive, closed before it answers: once it answers with the customer, focus goes to its table link", async () => {
    const user = userEvent.setup({ delay: null });
    const reread = deferred<SheetReply>();
    let reads = 0;
    rep(
      {
        "||": () => {
          reads += 1;
          return reads === 1 ? Promise.resolve(listOf(summary(ID, NAME))) : reread.promise;
        },
      },
      { [`POST ${RECORD}/archive`]: { status: 200, body: recordOf(ID, NAME, { archived: true }) } },
    );
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
    await user.click(rowLink(NAME));
    const dialog = await screen.findByRole("dialog", { name: NAME });
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    const confirmation = screen.getByRole("dialog", { name: "Zarchiwizować tego klienta?" });
    await user.click(within(confirmation).getByRole("button", { name: "Archiwizuj klienta" }));
    await within(dialog).findByRole("button", { name: "Przywróć klienta" });
    expect(screen.queryByRole("table", { name: "Lista klientów" })).toBeNull();

    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    reread.resolve(listOf(summary(ID, NAME, true)));
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();

    expect(document.activeElement).toBe(rowLink(NAME));
  });

  it("focus the rep moved while the list was loading is not taken back when the list answers", async () => {
    const user = userEvent.setup({ delay: null });
    const held = deferred<SheetReply>();
    rep({ "||": () => held.promise });
    mountAt(`/klienci/${ID}`);
    await screen.findByRole("dialog", { name: NAME }, { timeout: LOAD_MS });

    await user.keyboard("{Escape}");
    act(() => {
      searchBox().focus();
    });
    held.resolve(listOf(summary(ID, NAME)));
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();

    expect(document.activeElement).toBe(searchBox());
  });
});
