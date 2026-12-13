import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import {
  CUSTOMERS_URL,
  idOf,
  listOf,
  mountAt,
  NO_NOTES,
  recordOf,
  stubSheetApp,
  summary,
  unmountApp,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-1-44 (QA): every EKO-3-14 file runs warmSheetScreens() in beforeAll, before its own tests.
// The warm-up says it leaves no mount, stub, address or history entry behind. The sheet tests
// compare history lengths only against their own starting point, so an entry the warm-up pushed
// passes all of them (mutation EKO-1-44-M43). This file states the claim directly.

const ID = idOf(998);
const NAME = "Kontrast Wpis";

// The first call is the cold one (lazy screen import); the tests measure a warm call.
beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

describe("EKO-1-44 (QA): the sheet warm-up leaves nothing behind", () => {
  it("adds no history entry and leaves the address, the document and fetch as it found them", async () => {
    window.history.replaceState(null, "", "/");
    const entries = window.history.length;
    const fetchBefore = globalThis.fetch;

    await warmSheetScreens();

    expect(window.history.length).toBe(entries);
    expect(window.location.pathname).toBe("/");
    expect(document.body.innerHTML).toBe("");
    expect(globalThis.fetch).toBe(fetchBefore);
  });

  it("contrast: the same sheet opened from the table link instead of by its address adds one entry", async () => {
    window.history.replaceState(null, "", "/");
    const entries = window.history.length;
    const user = userEvent.setup({ delay: null });
    stubSheetApp(["rep"], { "||": listOf(summary(ID, NAME)) }, {
      [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
      [`GET ${CUSTOMERS_URL}/${ID}/notes`]: NO_NOTES,
    });
    mountAt("/klienci");

    await user.click(await screen.findByRole("link", { name: NAME }));
    await screen.findByRole("dialog", { name: NAME });

    expect(window.history.length).toBe(entries + 1);
  });
});
