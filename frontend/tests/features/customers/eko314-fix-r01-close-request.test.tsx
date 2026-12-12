import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { navigateTo } from "../../../src/routing/location";
import {
  CUSTOMERS_URL,
  historyStep,
  idOf,
  listOf,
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

vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-14 fix round 1, R-01 / human decision D-2: a close request that is not a keyboard Escape
// (Android's system Back, a CloseWatcher close) reaches the sheet as a bare `cancel` event. When the
// entry before the sheet is the customers list it goes back in history, so the next Back leaves the
// screen instead of reopening the sheet; Escape and the close button keep pushing /klienci (C-8).

const ID = idOf(141);
const NAME = "Pole Wsteczne";
const OTHER_ID = idOf(142);
const OTHER = "Sad Boczny";
const CLOSE = "Zamknij kartę klienta";
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep() {
  return stubSheetApp(["rep"], { "||": listOf(summary(ID, NAME), summary(OTHER_ID, OTHER)) }, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${CUSTOMERS_URL}/${OTHER_ID}`]: { status: 200, body: recordOf(OTHER_ID, OTHER) },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
  });
}

async function openFromTable(user: UserEvent, name = NAME): Promise<HTMLElement> {
  await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
  await user.click(rowLink(name));
  return screen.findByRole("dialog", { name });
}

// The browser's close request with no keydown before it, as Android's Back sends it.
function closeRequest(dialog: HTMLElement, cancelable = true) {
  act(() => {
    dialog.dispatchEvent(new Event("cancel", { cancelable }));
  });
}

// Resolves on the next popstate, or after a second without one, so a close that pushes instead of
// going back fails on the assertions after it rather than hanging the test.
function nextPopstate(): Promise<void> {
  return new Promise((done) => {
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
}

function expectFocusOnLink(id: string) {
  const active = document.activeElement;
  expect(active).toBeInstanceOf(HTMLAnchorElement);
  expect(active?.getAttribute("href")).toBe(`/klienci/${id}`);
}

describe("R-01 / D-2: a close request that is not Escape goes back to the list it came from", () => {
  it("on a sheet opened from the table, it goes back in history: the list shows, no entry is added, and Forward reopens the sheet", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    const entries = window.history.length;

    const moved = nextPopstate();
    closeRequest(dialog);
    await act(async () => {
      await moved;
    });

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries);
    expectFocusOnLink(ID);
    await historyStep("forward");
    expect(await screen.findByRole("dialog", { name: NAME })).toBeInTheDocument();
  });

  it("holds when the browser does not let the close request be cancelled (a sheet reopened without user activation)", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    const entries = window.history.length;

    const moved = nextPopstate();
    closeRequest(dialog, false);
    await act(async () => {
      await moved;
    });

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries);
  });

  it("an uncancellable close request with the edit form open closes the sheet back to the list, since the browser closes the dialog anyway", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Edytuj dane" }));
    await within(dialog).findByRole("button", { name: "Zapisz zmiany" });
    const entries = window.history.length;

    const moved = nextPopstate();
    closeRequest(dialog, false);
    await act(async () => {
      await moved;
    });

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries);
  });

  it("contrast: Escape and the close button still push /klienci (C-8), so history grows by one each", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    let entries = window.history.length;
    await user.click(within(dialog).getByRole("button", { name: CLOSE }));
    expect(window.location.pathname).toBe("/klienci");
    expect(window.history.length).toBe(entries + 1);

    await openFromTable(user);
    entries = window.history.length;
    await user.keyboard("{Escape}");
    expect(window.location.pathname).toBe("/klienci");
    expect(window.history.length).toBe(entries + 1);
  });

  it("a keyboard Escape the sheet's own keydown never saw (focus on the page body) still pushes /klienci", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    const entries = window.history.length;
    act(() => {
      if (document.activeElement instanceof HTMLElement) {
        document.activeElement.blur();
      }
    });

    fireEvent.keyDown(document.body, { key: "Escape" });
    closeRequest(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries + 1);
  });

  it("an uncancellable cancel the browser sends for a keyboard Escape still pushes /klienci, as the close button does", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    const entries = window.history.length;

    fireEvent.keyDown(document.body, { key: "Escape" });
    closeRequest(dialog, false);
    await settle();

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries + 1);
  });

  it("a sheet visited directly (no list entry before it) pushes /klienci on a close request", async () => {
    rep();
    mountAt(`/klienci/${ID}`);
    const dialog = await screen.findByRole("dialog", { name: NAME }, { timeout: LOAD_MS });
    const entries = window.history.length;

    closeRequest(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries + 1);
  });

  it("a sheet reached from another customer's sheet pushes /klienci on a close request, never going back into the other sheet", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    await openFromTable(user);
    // As an in-sheet link to another customer does (the duplicate warning, the tax ID conflict).
    act(() => {
      navigateTo(`/klienci/${OTHER_ID}`);
    });
    const other = await screen.findByRole("dialog", { name: OTHER });
    const entries = window.history.length;

    closeRequest(other);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries + 1);
  });
  it("the directly visited entry of a customer later opened from the table: Back onto it, a close request pushes /klienci, never stepping back past it", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    window.history.replaceState(null, "", "/");
    window.history.pushState(null, "", `/klienci/${ID}`);
    mountAt(`/klienci/${ID}`);
    const direct = await screen.findByRole("dialog", { name: NAME }, { timeout: LOAD_MS });
    await user.click(within(direct).getByRole("button", { name: CLOSE }));
    await openFromTable(user);
    await historyStep("back");
    await historyStep("back");
    const again = await screen.findByRole("dialog", { name: NAME });
    expect(window.location.pathname).toBe(`/klienci/${ID}`);

    closeRequest(again);
    await settle();

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(await screen.findByRole("table", { name: "Lista klientów" })).toBeInTheDocument();
  });

  it("the entry of a customer reached by an in-sheet link, later opened from the table: Back onto it, a close request pushes /klienci, never going back into the other sheet", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    await openFromTable(user, OTHER);
    // As an in-sheet link to another customer does (the duplicate warning, the tax ID conflict).
    act(() => {
      navigateTo(`/klienci/${ID}`);
    });
    const linked = await screen.findByRole("dialog", { name: NAME });
    await user.click(within(linked).getByRole("button", { name: CLOSE }));
    await openFromTable(user);
    await historyStep("back");
    await historyStep("back");
    const again = await screen.findByRole("dialog", { name: NAME });

    closeRequest(again);
    await settle();

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
