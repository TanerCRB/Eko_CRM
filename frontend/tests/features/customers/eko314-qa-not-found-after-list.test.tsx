import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { deferred } from "../../support/customers-http";
import {
  CUSTOMERS_URL,
  idOf,
  listOf,
  mountAt,
  NOT_FOUND,
  recordOf,
  stubSheetApp,
  summary,
  unmountApp,
  type SheetReply,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 K-03 (b) (QA): the sheet never fills a 404 with the list row. In the criterion's own
// test the read's 404 may land before the table is drawn, so a sheet that borrowed the row's name
// at its last render would still pass there. Here the read by id is held until the row is on
// screen, then answered: the sheet renders its answer with the row present behind it.

const ID = idOf(95);
const LISTED = summary(ID, "Rolnik X");
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

async function directVisitAnsweredAfterTheList(reply: SheetReply): Promise<void> {
  const held = deferred<SheetReply>();
  stubSheetApp(["rep"], { "||": listOf(LISTED) }, { [`GET ${CUSTOMERS_URL}/${ID}`]: () => held.promise });
  mountAt(`/klienci/${ID}`);
  const table = await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
  expect(within(table).getByRole("link", { name: "Rolnik X" })).toBeInTheDocument();
  await act(async () => {
    held.resolve(reply);
    await held.promise;
  });
}

describe("K-03 (b) (QA): a 404 answered while the row is on screen shows nothing of the row", () => {
  it("the not-found sheet is named 'Karta klienta' and holds neither the row's name nor a heading", async () => {
    await directVisitAnsweredAfterTheList(NOT_FOUND);

    const missing = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(missing).findByText("Nie znaleziono klienta.")).toBeInTheDocument();
    expect(missing).not.toHaveAccessibleName("Rolnik X");
    expect(within(missing).queryByText(/Rolnik X/)).toBeNull();
    expect(within(missing).queryByRole("heading", { level: 1 })).toBeNull();
  });

  it("contrast: the same visit answered 200 names the sheet after the record the read returned", async () => {
    await directVisitAnsweredAfterTheList({ status: 200, body: recordOf(ID, "Rolnik X") });

    const found = await screen.findByRole("dialog", { name: "Rolnik X" });
    expect(within(found).getByRole("heading", { level: 1, name: "Rolnik X" })).toBeInTheDocument();
  });
});
