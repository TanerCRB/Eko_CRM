import { act, fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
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
  sheet,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 fix round 1 (QA), D-2: a close request goes back in history only when the entry before
// the sheet is the customers list. The customers screen unmounts on any other screen, so its memory
// of how a sheet entry was reached starts again on every return. An entry from before that return,
// reached by a jump over several entries (the browser's history menu), was pushed by an earlier
// mount: here the entry before it is another customer's sheet, so the close request must push
// /klienci, never step back into that other sheet. The developer's tests only ever reach such
// entries within one mount, where the memory of "reached elsewhere" alone decides.

const OTHER_ID = idOf(181);
const OTHER = "Sad Poprzedni";
const ID = idOf(182);
const NAME = "Pole Skokowe";
const CLOSE = "Zamknij kartę klienta";
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep() {
  return stubSheetApp(["rep"], { "||": listOf(summary(OTHER_ID, OTHER), summary(ID, NAME)) }, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${CUSTOMERS_URL}/${OTHER_ID}`]: { status: 200, body: recordOf(OTHER_ID, OTHER) },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
  });
}

// An earlier visit to the customers screen: the other customer's sheet, an in-sheet link from it to
// this customer, then the dashboard, then the customers screen again (a fresh mount).
function earlierVisit() {
  window.history.replaceState(null, "", `/klienci/${OTHER_ID}`);
  window.history.pushState(null, "", `/klienci/${ID}`);
  window.history.pushState(null, "", "/");
  window.history.pushState(null, "", "/klienci");
}

// Jumps over several entries at once, as the browser's history menu does, and waits for it.
async function jump(delta: number) {
  const moved = new Promise<void>((done) => {
    window.addEventListener(
      "popstate",
      () => {
        done();
      },
      { once: true },
    );
  });
  window.history.go(delta);
  await act(async () => {
    await moved;
  });
}

// Resolves on the next popstate, or after a second without one.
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

async function closeRequestAndSettle(dialog: HTMLElement) {
  const moved = nextPopstate();
  act(() => {
    dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
  });
  await act(async () => {
    await moved;
  });
}

describe("D-2 (QA): a sheet entry an earlier mount pushed after another sheet is not 'after the list'", () => {
  it("jumped to from a fresh customers screen: a close request pushes /klienci instead of going back into the other sheet", async () => {
    rep();
    earlierVisit();
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });

    await jump(-2);
    const dialog = await screen.findByRole("dialog", { name: NAME });
    expect(window.location.pathname).toBe(`/klienci/${ID}`);

    await closeRequestAndSettle(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("the same customer opened from the table, then the new-customer page, then a jump to the earlier entry: a close request pushes /klienci", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    earlierVisit();
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
    await user.click(rowLink(NAME));
    await user.click(within(sheet(NAME)).getByRole("button", { name: CLOSE }));
    expect(screen.queryByRole("dialog")).toBeNull();
    act(() => {
      navigateTo("/klienci/nowy");
    });
    await historyStep("back");
    await screen.findByRole("table", { name: "Lista klientów" });

    // From the list (position 5): past the table-opened entry and the fresh list to the earlier one.
    await jump(-4);
    const dialog = await screen.findByRole("dialog", { name: NAME });
    expect(window.location.pathname).toBe(`/klienci/${ID}`);

    await closeRequestAndSettle(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("a row link clicked with Ctrl (a new tab, not this document) does not count as opening the sheet here: a jump to the earlier entry, then a close request, pushes /klienci", async () => {
    rep();
    earlierVisit();
    mountAt("/klienci");
    await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
    // The browser opens it elsewhere; this document stays on the list.
    fireEvent.click(rowLink(NAME), { ctrlKey: true });
    expect(window.location.pathname).toBe("/klienci");

    await jump(-2);
    const dialog = await screen.findByRole("dialog", { name: NAME });

    await closeRequestAndSettle(dialog);

    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
