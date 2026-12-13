import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import {
  CUSTOMERS_URL,
  fullLog,
  historyStep,
  idOf,
  LINK_URL,
  listOf,
  log,
  mountAt,
  OWNER,
  ownerSelect,
  recordOf,
  REGISTER,
  REMINDERS_URL,
  REPS_URL,
  rowLink,
  searchBox,
  settle,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
  type SheetCall,
} from "../../support/customer-sheet";
import { enter } from "../../support/customers-fields";
import { warmSheetList, warmSheetScreens } from "../../support/customers-warm";

vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-14 K-06: a scripted walk through the list, the sheet, its edit and archive, a direct
// visit and the create landing sends only today's requests plus this task's stated ones, and at
// every step the location holds only the path with the opaque id, history.state is null, the
// title is unchanged and holds no customer name, and browser storage is empty: the term and the
// owner are only ever in the request (ADR-0005-C12/C13).

const TERM = "Łąka  Górna";
const ID = idOf(91);
const NAME = "Gospodarstwo Prohibicja";
const NEW_ID = idOf(92);
const NEW_NAME = "Gospodarstwo Utworzone";
const ROW = summary(ID, NAME);
const RECORD = `${CUSTOMERS_URL}/${ID}`;
const TERM_QUERY = new URLSearchParams({ q: TERM.trim() }).toString();
const OWNER_QUERY = new URLSearchParams({ q: TERM.trim(), owner: OWNER.subject }).toString();

const LOCATION = /^\/klienci(\/nowy|\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})?$/;
let title = "";

beforeAll(warmSheetScreens);
beforeAll(warmSheetList);

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  title = document.title;
});

afterEach(() => {
  unmountApp();
});

function stub() {
  return stubSheetApp(
    ["manager"],
    {
      "||": listOf(ROW, summary(NEW_ID, NEW_NAME)),
      [`${TERM.trim()}||`]: listOf(ROW),
      [`${TERM.trim()}|${OWNER.subject}|`]: listOf(ROW),
    },
    {
      [`GET ${RECORD}`]: { status: 200, body: recordOf(ID, NAME) },
      [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
      [`POST ${RECORD}/archive`]: { status: 200, body: recordOf(ID, NAME, { archived: true }) },
      [`POST ${CUSTOMERS_URL}`]: { status: 201, body: recordOf(NEW_ID, NEW_NAME) },
    },
  );
}

function storedValues(): string {
  const values: string[] = [];
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (let index = 0; index < storage.length; index += 1) {
      const key = storage.key(index) ?? "";
      values.push(key, storage.getItem(key) ?? "");
    }
  }
  return values.join("\n");
}

// The state probes every step of the walk runs.
function expectNothingBeyondToday() {
  expect(window.location.pathname).toMatch(LOCATION);
  expect(window.location.search).toBe("");
  expect(window.location.hash).toBe("");
  expect(window.history.state).toBeNull();
  expect(document.title).toBe(title);
  for (const name of [NAME, NEW_NAME]) {
    expect(document.title).not.toContain(name);
  }
  expect(window.localStorage.length).toBe(0);
  expect(window.sessionStorage.length).toBe(0);
  for (const secret of [TERM.trim(), encodeURIComponent(TERM.trim()), OWNER.subject]) {
    expect(window.location.href).not.toContain(secret);
    expect(document.title).not.toContain(secret);
    expect(storedValues()).not.toContain(secret);
  }
}

// Requests only to the customer screens and the shell's own unchanged reads.
function expectOnlyKnownPaths(calls: readonly SheetCall[]) {
  const known = [
    `GET ${REMINDERS_URL}`,
    `GET ${LINK_URL}`,
    `GET ${REPS_URL}`,
    `GET ${VOIVODESHIPS_URL}`,
    `GET ${CUSTOMERS_URL}`,
    `GET ${CUSTOMERS_URL}?${TERM_QUERY}`,
    `GET ${CUSTOMERS_URL}?${OWNER_QUERY}`,
    `GET ${RECORD}`,
    `POST ${RECORD}/archive`,
    `POST ${CUSTOMERS_URL}`,
  ];
  for (const entry of fullLog(calls)) {
    expect(known).toContain(entry);
  }
}

function since(calls: readonly SheetCall[], start: number): string[] {
  return log(calls.slice(start));
}

describe("K-06: nothing beyond today's requests, location, history, title and storage", () => {
  it("the scripted walk sends the stated requests and leaves the term and owner only in them", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = stub();

    mountAt("/klienci");
    await screen.findByRole("link", { name: NAME });
    await within(ownerSelect()).findByRole("option", { name: OWNER.name });
    expect(since(calls, 0).sort()).toEqual([`GET ${REPS_URL}`, `GET ${CUSTOMERS_URL}`].sort());
    expectNothingBeyondToday();

    let start = calls.length;
    await user.type(searchBox(), `${TERM}{Enter}`);
    await waitFor(() => {
      expect(since(calls, start)).toEqual([`GET ${CUSTOMERS_URL}?${TERM_QUERY}`]);
    });
    await user.selectOptions(ownerSelect(), OWNER.subject);
    await waitFor(() => {
      expect(since(calls, start)).toHaveLength(2);
    });
    await screen.findByRole("link", { name: NAME });
    await settle();
    expect(since(calls, start)).toEqual([
      `GET ${CUSTOMERS_URL}?${TERM_QUERY}`,
      `GET ${CUSTOMERS_URL}?${OWNER_QUERY}`,
    ]);
    expectNothingBeyondToday();

    start = calls.length;
    await user.click(rowLink(NAME));
    const dialog = await screen.findByRole("dialog", { name: NAME });
    expectNothingBeyondToday();
    await user.click(within(dialog).getByRole("button", { name: "Edytuj dane" }));
    await within(dialog).findByRole("heading", { level: 1, name: "Edytuj klienta" });
    expectNothingBeyondToday();
    await user.click(within(dialog).getByRole("button", { name: "Anuluj" }));
    await user.click(within(dialog).getByRole("button", { name: "Zamknij kartę klienta" }));
    expectNothingBeyondToday();
    await historyStep("back");
    await screen.findByRole("dialog", { name: NAME });
    expectNothingBeyondToday();
    await historyStep("forward");
    expect(screen.queryByRole("dialog")).toBeNull();
    expectNothingBeyondToday();
    await settle();
    expect(since(calls, start)).toEqual([`GET ${RECORD}`, `GET ${VOIVODESHIPS_URL}`, `GET ${RECORD}`]);

    start = calls.length;
    await user.click(rowLink(NAME));
    const again = await screen.findByRole("dialog", { name: NAME });
    await user.click(within(again).getByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(
      within(screen.getByRole("dialog", { name: "Zarchiwizować tego klienta?" })).getByRole("button", {
        name: "Archiwizuj klienta",
      }),
    );
    await within(again).findByRole("button", { name: "Przywróć klienta" });
    await settle();
    expect(since(calls, start)).toEqual([
      `GET ${RECORD}`,
      `POST ${RECORD}/archive`,
      `GET ${CUSTOMERS_URL}?${OWNER_QUERY}`,
    ]);
    expectNothingBeyondToday();
    expectOnlyKnownPaths(calls);
    unmountApp();

    // A direct visit: the default list read and the manager's reps read are this task's additions.
    const direct = stub();
    mountAt(`/klienci/${ID}`);
    await screen.findByRole("dialog", { name: NAME });
    await screen.findByRole("link", { name: NAME });
    await settle();
    expect(log(direct.calls).sort()).toEqual([`GET ${REPS_URL}`, `GET ${CUSTOMERS_URL}`, `GET ${RECORD}`].sort());
    expectNothingBeyondToday();
    expectOnlyKnownPaths(direct.calls);
    unmountApp();

    // The create landing: the answer is shown from memory, and the list behind is read once.
    const created = stub();
    mountAt("/klienci/nowy");
    await screen.findByRole("heading", { level: 1, name: "Nowy klient" });
    await enter(user, screen.getByLabelText(/^Nazwa klienta/), NEW_NAME);
    await user.click(screen.getByRole("button", { name: "Zapisz klienta" }));
    await screen.findByRole("dialog", { name: NEW_NAME });
    await screen.findByRole("link", { name: NEW_NAME });
    await settle();
    expect(log(created.calls).sort()).toEqual(
      [`GET ${VOIVODESHIPS_URL}`, `POST ${CUSTOMERS_URL}`, `GET ${REPS_URL}`, `GET ${CUSTOMERS_URL}`].sort(),
    );
    expectNothingBeyondToday();
    expectOnlyKnownPaths(created.calls);
  });

  it("contrast: the term does go out as the list request's q, and the name is the dialog's name", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = stub();
    mountAt("/klienci");
    await screen.findByRole("link", { name: NAME });
    await user.type(searchBox(), `${TERM}{Enter}`);
    await waitFor(() => {
      expect(log(calls).some((entry) => entry.includes(TERM_QUERY))).toBe(true);
    });
    expect(new URL(`http://spa.test${CUSTOMERS_URL}?${TERM_QUERY}`).searchParams.get("q")).toBe(TERM.trim());
    await screen.findByRole("link", { name: NAME });
    await user.click(rowLink(NAME));
    expect(await screen.findByRole("dialog", { name: NAME })).toBeInTheDocument();
  });
});
