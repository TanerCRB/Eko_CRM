import { act, screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import {
  CUSTOMERS_URL,
  idOf,
  listOf,
  mountAt,
  recordOf,
  REGISTER,
  rowLink,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-14 fix round 1 (QA), D-2: the sheet tells a keyboard Escape's `cancel` from a close request
// with no key by a mark set on the Escape keydown. In a real browser an Escape the sheet handles
// itself (and prevents) is followed by no `cancel` at all, so the mark must not outlive that key:
// a later close request with no key, such as Android's Back, is still a close request. The
// existing tests only ever send a close request with no Escape before it, or one in the same task
// as the Escape, so a mark that lingers was guarded by nothing.

const ID = idOf(171);
const NAME = "Pole Znacznikowe";
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep() {
  return stubSheetApp(["rep"], { "||": listOf(summary(ID, NAME)) }, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
  });
}

async function openFromTable(user: UserEvent): Promise<HTMLElement> {
  await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
  await user.click(rowLink(NAME));
  return screen.findByRole("dialog", { name: NAME });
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

describe("D-2 (QA): an Escape the sheet handled does not turn a later close request into an Escape", () => {
  it("Escape closes the edit form; a close request with no key a moment later goes back to the list without adding an entry", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Edytuj dane" }));
    await within(dialog).findByRole("button", { name: "Zapisz zmiany" });

    // Handled and prevented by the sheet itself, so a browser sends no `cancel` for it.
    await user.keyboard("{Escape}");
    expect(within(dialog).getByRole("button", { name: "Edytuj dane" })).toBeInTheDocument();
    // A later task, as Android's Back arrives after the key.
    await act(async () => {
      await new Promise((done) => setTimeout(done, 20));
    });
    const entries = window.history.length;

    const moved = nextPopstate();
    const event = new Event("cancel", { cancelable: true });
    act(() => {
      dialog.dispatchEvent(event);
    });
    await act(async () => {
      await moved;
    });

    expect(event.defaultPrevented).toBe(true);
    expect(window.location.pathname).toBe("/klienci");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.history.length).toBe(entries);
  });
});
