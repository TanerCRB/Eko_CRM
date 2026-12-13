import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import {
  CUSTOMERS_URL,
  FAILED,
  historyStep,
  idOf,
  listOf,
  log,
  mountAt,
  NOT_FOUND,
  recordOf,
  REGISTER,
  settle,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
  type SheetReply,
} from "../../support/customer-sheet";
import { enter } from "../../support/customers-fields";
import { warmSheetScreens } from "../../support/customers-warm";

vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-14 K-03: arriving at /klienci/<id> other than from the table shows the list with the
// sheet open over it, and the sheet shows only what the read by id (or the create answer) said:
// never the list row, so an id out of scope and a nonexistent id look the same.

const LISTED = summary(idOf(51), "Rolnik X");
const OTHER = summary(idOf(52), "Sad Jabłkowy");
const UNLISTED_ID = idOf(59);
const NEW_ID = idOf(60);
const NEW_NAME = "Nowe Pole Testowe";
const TWIN_ID = idOf(61);

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function sheetText(): string {
  return screen.getByRole("dialog", { name: "Karta klienta" }).textContent;
}

describe("K-03: a direct visit shows the list with the sheet over it", () => {
  it("(a) a direct mount whose read answers 200 sends one default list read and one read by id", async () => {
    const { calls } = stubSheetApp(
      ["rep"],
      { "||": listOf(LISTED, OTHER) },
      { [`GET ${CUSTOMERS_URL}/${OTHER.id}`]: { status: 200, body: recordOf(OTHER.id, OTHER.name, { town: "Grójec" }) } },
    );
    mountAt(`/klienci/${OTHER.id}`);

    const opened = await screen.findByRole("dialog", { name: OTHER.name });
    expect(await within(opened).findByText("Grójec")).toBeInTheDocument();
    expect(await screen.findByRole("table", { name: "Lista klientów" })).toBeInTheDocument();
    await settle();
    expect(log(calls).sort()).toEqual([`GET ${CUSTOMERS_URL}`, `GET ${CUSTOMERS_URL}/${OTHER.id}`].sort());
  });

  it("(a) a manager's direct mount adds the reps read", async () => {
    const { calls } = stubSheetApp(
      ["manager"],
      { "||": listOf(LISTED, OTHER) },
      { [`GET ${CUSTOMERS_URL}/${OTHER.id}`]: { status: 200, body: recordOf(OTHER.id, OTHER.name) } },
    );
    mountAt(`/klienci/${OTHER.id}`);
    await screen.findByRole("dialog", { name: OTHER.name });
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();
    expect(log(calls).sort()).toEqual(
      ["GET /api/reps", `GET ${CUSTOMERS_URL}`, `GET ${CUSTOMERS_URL}/${OTHER.id}`].sort(),
    );
  });

  it("(b)/(c) a listed id read as 404 and an unlisted id read as 404 look the same, and show nothing of the row", async () => {
    stubSheetApp(["rep"], { "||": listOf(LISTED, OTHER) }, { [`GET ${CUSTOMERS_URL}/${LISTED.id}`]: NOT_FOUND });
    mountAt(`/klienci/${LISTED.id}`);
    await screen.findByRole("table", { name: "Lista klientów" });
    const listedSheet = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(listedSheet).findByText("Nie znaleziono klienta.")).toBeInTheDocument();
    expect(within(listedSheet).queryByText(/Rolnik X/)).toBeNull();
    expect(within(listedSheet).queryByText("Kraj")).toBeNull();
    expect(within(listedSheet).queryByRole("heading", { level: 1 })).toBeNull();
    const listedText = sheetText();
    unmountApp();

    stubSheetApp(["rep"], { "||": listOf(LISTED, OTHER) }, { [`GET ${CUSTOMERS_URL}/${UNLISTED_ID}`]: NOT_FOUND });
    mountAt(`/klienci/${UNLISTED_ID}`);
    await screen.findByRole("table", { name: "Lista klientów" });
    const unlistedSheet = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(unlistedSheet).findByText("Nie znaleziono klienta.")).toBeInTheDocument();
    expect(sheetText()).toBe(listedText);
  });

  it("(d) a read answering 500 shows the read-failure text in a sheet named 'Karta klienta'", async () => {
    stubSheetApp(["rep"], { "||": listOf(LISTED) }, { [`GET ${CUSTOMERS_URL}/${LISTED.id}`]: FAILED });
    mountAt(`/klienci/${LISTED.id}`);
    const failed = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(failed).findByText("Nie udało się wczytać klienta.")).toBeInTheDocument();
    expect(within(failed).queryByText(/Rolnik X/)).toBeNull();
  });

  it("(e) a location id that is not a UUID shows the not-found text and sends no customer request", async () => {
    const { calls } = stubSheetApp(["rep"], { "||": listOf(LISTED) });
    mountAt("/klienci/abc");
    const missing = await screen.findByRole("dialog", { name: "Karta klienta" });
    expect(await within(missing).findByText("Nie znaleziono klienta.")).toBeInTheDocument();
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();
    expect(log(calls)).toEqual([`GET ${CUSTOMERS_URL}`]);
  });

  it("(f) /klienci/nowy is the full-page form, with no table and no sheet", async () => {
    stubSheetApp(["rep"], { "||": listOf(LISTED) }, { [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER } });
    mountAt("/klienci/nowy");
    expect(await screen.findByRole("heading", { level: 1, name: "Nowy klient" })).toBeInTheDocument();
    await settle();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("(g) a create lands in the sheet from the create answer with its warning, and one default list read", async () => {
    const user = userEvent.setup({ delay: null });
    const created: SheetReply = {
      status: 201,
      body: {
        ...recordOf(NEW_ID, NEW_NAME, { town: "Błonie" }),
        likely_duplicates: [{ customer_id: TWIN_ID, matched: ["name_and_town"] }],
      },
    };
    const { calls } = stubSheetApp(
      ["rep"],
      { "||": listOf(LISTED, summary(NEW_ID, NEW_NAME)) },
      {
        [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
        "POST /api/customers": created,
        [`GET ${CUSTOMERS_URL}/${NEW_ID}`]: { status: 200, body: recordOf(NEW_ID, NEW_NAME, { town: "Błonie" }) },
      },
    );
    mountAt("/klienci/nowy");
    await screen.findByRole("heading", { level: 1, name: "Nowy klient" });
    await enter(user, screen.getByLabelText(/^Nazwa klienta/), NEW_NAME);
    const before = calls.length;
    await user.click(screen.getByRole("button", { name: "Zapisz klienta" }));

    const landed = await screen.findByRole("dialog", { name: NEW_NAME });
    expect(window.location.pathname).toBe(`/klienci/${NEW_ID}`);
    expect(within(landed).getByText("Błonie")).toBeInTheDocument();
    expect(within(landed).getByRole("link", { name: /^Otwórz klienta 1/ })).toHaveAttribute(
      "href",
      `/klienci/${TWIN_ID}`,
    );
    expect(await screen.findByRole("link", { name: NEW_NAME })).toHaveAttribute("href", `/klienci/${NEW_ID}`);
    await settle();
    expect(log(calls.slice(before))).toEqual(["POST /api/customers", `GET ${CUSTOMERS_URL}`]);

    // Contrast (EKO-3-09 R-01): the same location reached again by Back and Forward reads by id.
    await historyStep("back");
    await screen.findByRole("heading", { level: 1, name: "Nowy klient" });
    await historyStep("forward");
    await screen.findByRole("dialog", { name: NEW_NAME });
    await settle();
    expect(log(calls).filter((entry) => entry === `GET ${CUSTOMERS_URL}/${NEW_ID}`)).toHaveLength(1);
  });

  it("edges: a failed list read behind a found record shows the record and the list alert", async () => {
    stubSheetApp(["rep"], { "||": FAILED }, { [`GET ${CUSTOMERS_URL}/${OTHER.id}`]: { status: 200, body: recordOf(OTHER.id, OTHER.name) } });
    mountAt(`/klienci/${OTHER.id}`);
    expect(await screen.findByRole("dialog", { name: OTHER.name })).toBeInTheDocument();
    expect(await screen.findByText("Nie udało się wczytać listy klientów.")).toBeInTheDocument();
  });

  it("edges: /klienci/ with a trailing slash is the list with no sheet", async () => {
    stubSheetApp(["rep"], { "||": listOf(LISTED) });
    mountAt("/klienci/");
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
