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
  sheet,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-14 K-04 / K-05 (QA): the browser's own close request. A `cancel` event reaches a dialog
// without any keydown (a close request that is not an Escape keydown, or a keydown the page did
// not prevent), and React passes a nested dialog's `cancel` up through the component tree. The
// keyboard tests never send one, so these dispatch it directly: on the archive confirmation it
// closes the confirmation only; on the sheet itself it closes the innermost layer and is
// prevented, so the browser never closes the sheet behind React's back.

const ID = idOf(91);
const NAME = "Łąka Cancelowa";
const ROW = summary(ID, NAME);
const CONFIRMATION = "Zarchiwizować tego klienta?";
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

function rep() {
  return stubSheetApp(["rep"], { "||": listOf(ROW) }, {
    [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
  });
}

async function openFromTable(user: UserEvent): Promise<HTMLElement> {
  await screen.findByRole("table", { name: "Lista klientów" }, { timeout: LOAD_MS });
  await user.click(rowLink(NAME));
  return screen.findByRole("dialog", { name: NAME });
}

// Dispatches the browser's close request on one dialog and says whether it was prevented.
function closeRequest(dialog: HTMLElement): boolean {
  const event = new Event("cancel", { cancelable: true });
  act(() => {
    dialog.dispatchEvent(event);
  });
  return event.defaultPrevented;
}

describe("K-04/K-05 (QA): the native cancel closes only the innermost layer", () => {
  it("a cancel on the archive confirmation closes the confirmation only; the sheet and the location stay", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
    const inner = screen.getByRole("dialog", { name: CONFIRMATION });
    // EKO-3-14 D-2: a sheet that wrongly took this cancel would close by going back in history,
    // which lands only on the next popstate; so wait for one (bounded) before looking.
    const moved = new Promise<void>((done) => {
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

    closeRequest(inner);
    await act(async () => {
      await moved;
    });

    expect(screen.queryByRole("dialog", { name: CONFIRMATION })).toBeNull();
    expect(sheet(NAME)).toBeInTheDocument();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);
  });

  it("contrast: the same cancel on the sheet with no inner layer closes the sheet, and is prevented", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    // EKO-3-14 D-2: on a sheet opened from the table this close goes back in history, which
    // completes on the next popstate; bounded, so a close that never moves fails below.
    const moved = new Promise<void>((done) => {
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

    const prevented = closeRequest(dialog);
    await act(async () => {
      await moved;
    });

    expect(prevented).toBe(true);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(window.location.pathname).toBe("/klienci");
  });

  it("a cancel on the sheet while editing acts as 'Anuluj': back to the record, the sheet stays, and is prevented", async () => {
    const user = userEvent.setup({ delay: null });
    rep();
    mountAt("/klienci");
    const dialog = await openFromTable(user);
    await user.click(within(dialog).getByRole("button", { name: "Edytuj dane" }));
    await within(dialog).findByRole("button", { name: "Zapisz zmiany" });

    const prevented = closeRequest(dialog);

    expect(prevented).toBe(true);
    expect(within(sheet(NAME)).getByRole("button", { name: "Edytuj dane" })).toBeInTheDocument();
    expect(within(sheet(NAME)).queryByRole("button", { name: "Zapisz zmiany" })).toBeNull();
    expect(window.location.pathname).toBe(`/klienci/${ID}`);
  });
});
