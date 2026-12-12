import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { declared, rulesFor } from "../../support/cssom";
import {
  bodyRows,
  idOf,
  listOf,
  mountAt,
  region,
  rowLink,
  searchBox,
  stubSheetApp,
  summary,
  table,
  unmountApp,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 K-01: /klienci shows the list read's answer as a table in a labelled, focusable region
// that scrolls sideways, in the server's order, with nothing filtered, capped or re-sorted. The
// real sideways scrolling is measured by the runtime test; here the markup and the CSSOM rule.

const ZENON = summary(idOf(1), "Zenon");
const ADAM = summary(idOf(2), "Adam", true);
const MARTA = summary(idOf(3), "Marta");
const DEFAULT = "||";

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function cellTexts(row: HTMLElement): string[] {
  return within(row)
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
}

describe("K-01: the customers table answers the list read, nothing else", () => {
  it("(a) gives one row per listed customer in the answer's order: name link, country, archived mark", async () => {
    stubSheetApp(["rep"], { [DEFAULT]: listOf(ZENON, ADAM, MARTA) });
    mountAt("/klienci");

    await screen.findByRole("table", { name: "Lista klientów" });
    const rows = bodyRows();
    expect(rows).toHaveLength(3);
    const names = rows.map((row) => within(row).getByRole("link").textContent);
    expect(names).toEqual(["Zenon", "Adam", "Marta"]);
    for (const [row, customer] of [
      [rows[0], ZENON],
      [rows[1], ADAM],
      [rows[2], MARTA],
    ] as const) {
      if (row === undefined) {
        throw new Error("missing row");
      }
      const link = within(row).getByRole("link", { name: customer.name });
      expect(link).toHaveAttribute("href", `/klienci/${customer.id}`);
      expect(within(row).getByText("Polska")).toBeInTheDocument();
    }
    expect(within(rows[1] ?? document.body).getByText("Zarchiwizowany")).toBeInTheDocument();
    expect(within(rows[0] ?? document.body).queryByText("Zarchiwizowany")).toBeNull();
    expect(within(rows[2] ?? document.body).queryByText("Zarchiwizowany")).toBeNull();
  });

  it("contrast: an answer without A gives no row for A, and [A, B] shows A first", async () => {
    stubSheetApp(["rep"], { [DEFAULT]: listOf(ZENON, MARTA) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(bodyRows()).toHaveLength(2);
    expect(within(table()).queryByRole("link", { name: "Adam" })).toBeNull();
    unmountApp();

    stubSheetApp(["rep"], { [DEFAULT]: listOf(ADAM, ZENON) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(bodyRows().map((row) => within(row).getByRole("link").textContent)).toEqual([
      "Adam",
      "Zenon",
    ]);
  });

  it("(b) the table sits in a focusable region named 'Lista klientów' that Tab reaches", async () => {
    const user = userEvent.setup({ delay: null });
    stubSheetApp(["rep"], { [DEFAULT]: listOf(ZENON, ADAM, MARTA) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });

    const wrapper = region();
    expect(wrapper).toContainElement(table());
    expect(wrapper.tabIndex).toBe(0);
    searchBox().focus();
    let reached = false;
    for (let press = 0; press < 20 && !reached; press += 1) {
      await user.tab();
      reached = document.activeElement === wrapper;
    }
    expect(reached).toBe(true);
  });

  it("(c) a stylesheet rule matching the region declares overflow-x: auto", async () => {
    stubSheetApp(["rep"], { [DEFAULT]: listOf(ZENON) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });

    const rules = rulesFor(region(), "overflow-x", null);
    expect(rules.length).toBeGreaterThan(0);
    const last = rules.at(-1);
    expect(last === undefined ? null : declared(last, "overflow-x")).toBe("auto");
  });

  it("(d) a manager's first cell in every row is the row's checkbox; a rep has no checkbox column", async () => {
    stubSheetApp(["manager"], { [DEFAULT]: listOf(ZENON, ADAM, MARTA) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    await screen.findByRole("combobox", { name: "Opiekun klienta" });
    for (const row of bodyRows()) {
      const first = within(row).getAllByRole("cell")[0];
      if (first === undefined) {
        throw new Error("row without cells");
      }
      const name = within(row).getByRole("link").textContent;
      expect(within(first).getByRole("checkbox", { name: `Zaznacz: ${name}` })).toBeInTheDocument();
    }
    unmountApp();

    stubSheetApp(["rep"], { [DEFAULT]: listOf(ZENON, ADAM, MARTA) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(within(table()).queryAllByRole("checkbox")).toHaveLength(0);
  });

  it("(e) every column header has a non-empty accessible name, for a rep and a manager", async () => {
    for (const roles of [["rep"], ["manager"]] as const) {
      stubSheetApp([...roles], { [DEFAULT]: listOf(ZENON) });
      mountAt("/klienci");
      await screen.findByRole("table", { name: "Lista klientów" });
      if (roles[0] === "manager") {
        await screen.findByRole("combobox", { name: "Opiekun klienta" });
      }
      const headers = within(table()).getAllByRole("columnheader");
      expect(headers.length).toBeGreaterThanOrEqual(3);
      expect(within(table()).getAllByRole("columnheader", { name: /\S/ })).toHaveLength(headers.length);
      unmountApp();
    }
  });

  it("edges: twins link their own ids, markup and diacritics stay text, a 120-character name is whole", async () => {
    const long = "Ł".repeat(120);
    const twinOne = summary(idOf(11), "Łąki i Zboża");
    const twinTwo = summary(idOf(12), "Łąki i Zboża");
    const markup = summary(idOf(13), "<b>x</b>");
    const longOne = summary(idOf(14), long);
    stubSheetApp(["rep"], { [DEFAULT]: listOf(twinOne, twinTwo, markup, longOne) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });

    expect(bodyRows()).toHaveLength(4);
    expect(rowLink("Łąki i Zboża", 0)).toHaveAttribute("href", `/klienci/${twinOne.id}`);
    expect(rowLink("Łąki i Zboża", 1)).toHaveAttribute("href", `/klienci/${twinTwo.id}`);
    expect(rowLink("<b>x</b>")).toBeInTheDocument();
    expect(table().querySelector("b")).toBeNull();
    const longRow = bodyRows()[3];
    expect(longRow === undefined ? [] : cellTexts(longRow)).toContain(long);
  });

  it("edges: zero customers give no table and the unchanged first-customer empty state", async () => {
    stubSheetApp(["rep"], {
      [DEFAULT]: listOf(),
      "||archived": listOf(),
    });
    mountAt("/klienci");
    expect(await screen.findByText("Nie masz jeszcze klientów")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "Lista klientów" })).toBeNull();
  });

  it("edges: 500 customers give 500 rows", async () => {
    const many = Array.from({ length: 500 }, (_, index) => summary(idOf(1000 + index), `Klient ${String(index)}`));
    stubSheetApp(["rep"], { [DEFAULT]: listOf(...many) });
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(bodyRows()).toHaveLength(500);
  });
});
