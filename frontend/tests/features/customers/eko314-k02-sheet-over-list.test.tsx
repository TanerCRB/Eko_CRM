import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { enter } from "../../support/customers-fields";
import { deferred } from "../../support/customers-http";
import {
  bodyRows,
  CUSTOMERS_URL,
  historyStep,
  idOf,
  listOf,
  listReads,
  log,
  mountAt,
  OWNER,
  ownerSelect,
  recordOf,
  rowLink,
  searchBox,
  settle,
  sheet,
  stateButton,
  stubSheetApp,
  summary,
  table,
  unmountApp,
  type SheetCall,
  type SheetReply,
} from "../../support/customer-sheet";
import { warmSheetList, warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 K-02: a name opens that customer at /klienci/<id> in a sheet over the list, which stays
// mounted and unchanged behind it: its term, state filter, owner, rows and selection, with no new
// list request. Back and Forward close and reopen the sheet; closing pushes /klienci, so Back after
// a close reopens it. The sheet's geometry is measured by the runtime test.

const TERM = "Rzepak";
const ALL = summary(idOf(1), "Gospodarstwo Ogólne");
const P = summary(idOf(21), "Pole Pierwsze", true);
const Q = summary(idOf(22), "Pole Drugie");
const R = summary(idOf(23), "Pole Trzecie", true);
const SCOPED = `${TERM}|${OWNER.subject}|archived`;

beforeAll(warmSheetScreens);
beforeAll(warmSheetList);

afterEach(() => {
  unmountApp();
});

function reads(calls: readonly SheetCall[], id: string): number {
  return log(calls).filter((entry) => entry === `GET ${CUSTOMERS_URL}/${id}`).length;
}

function rowNames(): (string | null)[] {
  return bodyRows().map((row) => within(row).getByRole("link").textContent);
}

// The manager's list with a term, "Archiwum" and an owner picked and one row ticked.
async function scopedList(user: UserEvent) {
  const stub = stubSheetApp(
    ["manager"],
    {
      "||": listOf(ALL),
      [`${TERM}||`]: listOf(P, Q),
      [`${TERM}||archived`]: listOf(P, Q, R),
      [SCOPED]: listOf(P, Q, R),
      [`Owies|${OWNER.subject}|archived`]: listOf(R),
    },
    {
      [`GET ${CUSTOMERS_URL}/${P.id}`]: { status: 200, body: recordOf(P.id, P.name, { archived: true }) },
      [`GET ${CUSTOMERS_URL}/${Q.id}`]: { status: 200, body: recordOf(Q.id, Q.name) },
      [`GET ${CUSTOMERS_URL}/${R.id}`]: { status: 200, body: recordOf(R.id, R.name, { archived: true }) },
    },
  );
  mountAt("/klienci");
  await screen.findByRole("table", { name: "Lista klientów" });
  // EKO-1-44: the term is pasted: K-02 is about the sheet, and keystrokes re-render the list once
  // each; the typing pause still applies, so the read below waits for it as before.
  await enter(user, searchBox(), TERM);
  await waitFor(() => {
    expect(listReads(stub.calls)).toContain(`GET ${CUSTOMERS_URL}?q=${TERM}`);
  });
  await screen.findByRole("link", { name: Q.name });
  await user.click(stateButton("Archiwum"));
  await screen.findByRole("link", { name: R.name });
  await within(ownerSelect()).findByRole("option", { name: OWNER.name });
  await user.selectOptions(ownerSelect(), OWNER.subject);
  await waitFor(() => {
    expect(listReads(stub.calls).at(-1)).toContain(`owner=${OWNER.subject}`);
  });
  await screen.findByRole("link", { name: R.name });
  await user.click(screen.getByRole("checkbox", { name: `Zaznacz: ${P.name}` }));
  return stub;
}

function expectListAsBefore() {
  expect(searchBox()).toHaveValue(TERM);
  expect(stateButton("Archiwum")).toHaveAttribute("aria-pressed", "true");
  expect(ownerSelect().value).toBe(OWNER.subject);
  expect(screen.getByRole("checkbox", { name: `Zaznacz: ${P.name}` })).toBeChecked();
  expect(screen.getByRole("checkbox", { name: `Zaznacz: ${Q.name}` })).not.toBeChecked();
  expect(rowNames()).toEqual([P.name, Q.name, R.name]);
}

describe("K-02: the sheet opens over the still-mounted, unchanged list", () => {
  it("a name opens /klienci/<id> in a sheet; Back, Forward and the close button keep the list as it was", async () => {
    const user = userEvent.setup({ delay: null });
    const stub = await scopedList(user);
    const listed = listReads(stub.calls).length;
    const length = window.history.length;

    await user.click(rowLink(Q.name));
    expect(window.location.pathname).toBe(`/klienci/${Q.id}`);
    expect(window.history.length).toBe(length + 1);
    const opened = await screen.findByRole("dialog", { name: Q.name });
    expect(within(opened).getByRole("heading", { level: 1, name: Q.name })).toBeInTheDocument();
    expect(reads(stub.calls, Q.id)).toBe(1);
    expectListAsBefore();
    expect(listReads(stub.calls)).toHaveLength(listed);

    await historyStep("back");
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expectListAsBefore();
    await settle();
    expect(listReads(stub.calls)).toHaveLength(listed);

    await historyStep("forward");
    await screen.findByRole("dialog", { name: Q.name });
    expect(window.location.pathname).toBe(`/klienci/${Q.id}`);
    expect(reads(stub.calls, Q.id)).toBe(2);
    expectListAsBefore();
    expect(listReads(stub.calls)).toHaveLength(listed);

    const beforeClose = window.history.length;
    await user.click(within(sheet(Q.name)).getByRole("button", { name: "Zamknij kartę klienta" }));
    expect(window.location.pathname).toBe("/klienci");
    expect(window.history.length).toBe(beforeClose + 1);
    expect(window.history.state).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
    expectListAsBefore();
    await settle();
    expect(listReads(stub.calls)).toHaveLength(listed);

    await historyStep("back");
    await screen.findByRole("dialog", { name: Q.name });
    expect(window.location.pathname).toBe(`/klienci/${Q.id}`);
    expect(reads(stub.calls, Q.id)).toBe(3);
    expect(listReads(stub.calls)).toHaveLength(listed);
  });

  it("contrast: after closing, a new term sends exactly one list request carrying it", async () => {
    const user = userEvent.setup({ delay: null });
    const stub = await scopedList(user);
    await user.click(rowLink(Q.name));
    await screen.findByRole("dialog", { name: Q.name });
    await user.click(screen.getByRole("button", { name: "Zamknij kartę klienta" }));
    const listed = listReads(stub.calls).length;

    await user.clear(searchBox());
    await user.type(searchBox(), "Owies{Enter}");
    await waitFor(() => {
      expect(listReads(stub.calls)).toHaveLength(listed + 1);
    });
    await settle();
    expect(listReads(stub.calls)).toHaveLength(listed + 1);
    expect(listReads(stub.calls).at(-1)).toBe(
      `GET ${CUSTOMERS_URL}?q=Owies&owner=${OWNER.subject}&state=archived`,
    );
  });

  it("contrast: another row's name opens that row's record, and only the row changes", async () => {
    const user = userEvent.setup({ delay: null });
    await scopedList(user);
    await user.click(rowLink(R.name));
    const opened = await screen.findByRole("dialog", { name: R.name });
    expect(window.location.pathname).toBe(`/klienci/${R.id}`);
    expect(within(opened).getByRole("heading", { level: 1, name: R.name })).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: Q.name })).toBeNull();
    expectListAsBefore();
  });

  it("edges: the first and the last row open, twins open their own id, a modified click opens no sheet", async () => {
    const user = userEvent.setup({ delay: null });
    const first = summary(idOf(31), "Łąki");
    const second = summary(idOf(32), "Łąki");
    const last = summary(idOf(33), "Zboża");
    stubSheetApp(
      ["rep"],
      { "||": listOf(first, second, last) },
      {
        [`GET ${CUSTOMERS_URL}/${first.id}`]: { status: 200, body: recordOf(first.id, first.name, { town: "Pierwsza" }) },
        [`GET ${CUSTOMERS_URL}/${second.id}`]: { status: 200, body: recordOf(second.id, second.name, { town: "Druga" }) },
        [`GET ${CUSTOMERS_URL}/${last.id}`]: { status: 200, body: recordOf(last.id, last.name) },
      },
    );
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });

    act(() => {
      fireEvent.click(rowLink(last.name), { ctrlKey: true });
    });
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();

    await user.click(rowLink("Łąki", 1));
    const twin = await screen.findByRole("dialog", { name: "Łąki" });
    expect(window.location.pathname).toBe(`/klienci/${second.id}`);
    expect(await within(twin).findByText("Druga")).toBeInTheDocument();
    await user.click(within(twin).getByRole("button", { name: "Zamknij kartę klienta" }));

    await user.click(rowLink("Łąki", 0));
    expect(await within(await screen.findByRole("dialog", { name: "Łąki" })).findByText("Pierwsza")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Zamknij kartę klienta" }));

    await user.click(rowLink(last.name));
    expect(await screen.findByRole("dialog", { name: last.name })).toBeInTheDocument();
    expect(table()).toBeInTheDocument();
  });

  it("edges: a record answer for an id the sheet no longer shows is never shown", async () => {
    const user = userEvent.setup({ delay: null });
    const late = summary(idOf(41), "Spóźniony");
    const shown = summary(idOf(42), "Pokazany");
    const held = deferred<SheetReply>();
    stubSheetApp(
      ["rep"],
      { "||": listOf(late, shown) },
      {
        [`GET ${CUSTOMERS_URL}/${late.id}`]: () => held.promise,
        [`GET ${CUSTOMERS_URL}/${shown.id}`]: { status: 200, body: recordOf(shown.id, shown.name) },
      },
    );
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" });

    await user.click(rowLink(late.name));
    await screen.findByRole("dialog", { name: "Karta klienta" });
    await user.click(screen.getByRole("button", { name: "Zamknij kartę klienta" }));
    await user.click(rowLink(shown.name));
    await screen.findByRole("dialog", { name: shown.name });
    held.resolve({ status: 200, body: recordOf(late.id, late.name) });
    await settle();
    expect(screen.getByRole("dialog", { name: shown.name })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 1, name: late.name })).toBeNull();
  });
});
