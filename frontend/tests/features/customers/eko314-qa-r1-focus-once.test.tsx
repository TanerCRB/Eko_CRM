import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { deferred } from "../../support/customers-http";
import {
  CUSTOMERS_URL,
  idOf,
  listOf,
  mountAt,
  recordOf,
  REGISTER,
  rowLink,
  searchBox,
  settle,
  stubSheetApp,
  summary,
  unmountApp,
  VOIVODESHIPS_URL,
  type SheetReply,
} from "../../support/customer-sheet";
import { warmSheetScreens } from "../../support/customers-warm";

// EKO-3-14 fix round 1 (QA), D-4: the focus target of a close is held until the list answers, and
// is used once. When the rep had already moved focus by then, the target is dropped, not kept for a
// later answer: a list read the rep starts afterwards, with focus on the page, must not pull focus
// to the closed customer's row. The developer's "focus the rep moved ... is not taken back" test
// looks only at the first answer, so a target never let go was guarded by nothing.

const ID = idOf(191);
const NAME = "Pole Jednorazowe";
const TERM = "Pole";
// The lazy customers screen can take longer than the default second on a loaded machine.
const LOAD_MS = 5_000;

beforeAll(warmSheetScreens);

afterEach(() => {
  unmountApp();
});

describe("D-4 (QA): a held focus target is used once", () => {
  it("dropped when the rep moved focus before the list answered: a later search answer leaves focus where the rep left it", async () => {
    const user = userEvent.setup({ delay: null });
    const held = deferred<SheetReply>();
    stubSheetApp(["rep"], { "||": () => held.promise, [`${TERM}||`]: listOf(summary(ID, NAME)) }, {
      [`GET ${CUSTOMERS_URL}/${ID}`]: { status: 200, body: recordOf(ID, NAME) },
      [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
    });
    mountAt(`/klienci/${ID}`);
    await screen.findByRole("dialog", { name: NAME }, { timeout: LOAD_MS });
    await user.keyboard("{Escape}");
    act(() => {
      searchBox().focus();
    });
    held.resolve(listOf(summary(ID, NAME)));
    await screen.findByRole("table", { name: "Lista klientów" });
    await settle();
    expect(document.activeElement).toBe(searchBox());

    await user.type(searchBox(), TERM);
    // The rep clicks on the page while the search waits for its delay.
    await user.click(document.body);
    expect(document.activeElement).toBe(document.body);
    await act(async () => {
      await new Promise((done) => setTimeout(done, 600));
    });
    await settle();

    expect(within(screen.getByRole("table", { name: "Lista klientów" })).getByRole("link", { name: NAME })).toBe(
      rowLink(NAME),
    );
    expect(document.activeElement).toBe(document.body);
  });
});
