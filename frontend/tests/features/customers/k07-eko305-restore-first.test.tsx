import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  CUSTOMER_URL,
  OTHER_NIP,
  RESTORE_URL,
  openCustomer,
  openEditForm,
  requests,
  storedWith,
  inForm,
} from "../../support/customers-edit";
import {
  ENTERED,
  changeEveryField,
  enteredBody,
  expectEnteredValuesKept,
  foreign,
} from "../../support/customers-every-field";
import {
  CUSTOMERS_URL,
  deferred,
  inOrder,
  type CustomerReply,
  type RecordedCall,
  type ReplySource,
} from "../../support/customers-http";
import { warmCustomerForm, warmCustomerScreens } from "../../support/customers-warm";

// The form renders a short country list (EKO-1-44, support/customers-countries.ts).
vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-05 K-07, D-3 F-1 A: an edit answered 409 {"detail":"restore it first"} keeps the form and
// every entered value, says the customer must be restored first and offers restore; a later save
// resends the same body. The refusal itself is the server's (K-04); only its display is here.

const RESTORE_FIRST =
  "Ten klient jest zarchiwizowany. Przywróć go, aby zmienić jego dane. Wprowadzone zmiany pozostały w formularzu.";
const SAVE_FAILED = "Nie udało się zapisać klienta. Spróbuj ponownie.";
const RESTORED = "Klient przywrócony. Zapisz zmiany ponownie, aby je zachować.";
const RESTORE_FAILED = "Nie udało się przywrócić klienta. Spróbuj ponownie.";


const restoreFirst: CustomerReply = { status: 409, body: { detail: "restore it first" } };
const restoredAnswer: CustomerReply = { status: 200, body: { ...foreign, archived: false } };
const savedAnswer = storedWith({
  name: "Gospodarstwo Zażółć",
  tax_id: OTHER_NIP,
  archived: false,
});

beforeAll(warmCustomerScreens);
beforeAll(warmCustomerForm);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});


function formAlert() {
  return within(screen.getByRole("form", { name: "Edytuj klienta" }))
    .getAllByRole("alert")
    .find((element) => element.classList.contains("form-alert"));
}

function restoreButton() {
  return screen.queryByRole("button", { name: "Przywróć klienta" });
}

// The restore the refusal offers, looked up inside the form it is offered in, to be pressed.
function offeredRestore() {
  return inForm().getByRole("button", { name: "Przywróć klienta" });
}

async function refusedEdit(put: ReplySource, routes: Record<string, ReplySource> = {}) {
  const user = userEvent.setup({ delay: null });
  const { calls } = await openCustomer(foreign, { [`PUT ${CUSTOMER_URL}`]: put, ...routes });
  await openEditForm(user);
  await changeEveryField(user);
  await user.click(inForm().getByRole("button", { name: "Zapisz zmiany" }));
  return { calls, user };
}

const puts = (calls: readonly RecordedCall[]) => requests(calls, "PUT", CUSTOMER_URL);
const restores = (calls: readonly RecordedCall[]) => requests(calls, "POST", RESTORE_URL);

describe("K-07 D-3 F-1 A: an edit refused with restore-it-first keeps the form and offers restore", () => {
  it("shows the dedicated restore-first message, marks no field, and keeps every value", async () => {
    const { calls } = await refusedEdit(restoreFirst);

    expect(await screen.findByText(RESTORE_FIRST)).toBeVisible();
    expect(formAlert()).toHaveTextContent(RESTORE_FIRST);
    expect(screen.queryByText(SAVE_FAILED)).not.toBeInTheDocument();
    expect(document.querySelectorAll('[aria-invalid="true"]')).toHaveLength(0);
    expectEnteredValuesKept();
    expect(puts(calls)).toHaveLength(1);
    expect(puts(calls)[0]?.body).toEqual(enteredBody);
    // Nothing is re-read: the one read by id is the screen's own, before the edit.
    expect(requests(calls, "GET", CUSTOMER_URL)).toHaveLength(1);
    expect(window.location.pathname).toBe(`/klienci/${foreign.id}`);
  });

  it("the offered restore sends exactly one POST …/restore with no body, and nothing else", async () => {
    const { calls, user } = await refusedEdit(restoreFirst, {
      [`POST ${RESTORE_URL}`]: restoredAnswer,
    });
    await screen.findByText(RESTORE_FIRST);
    const before = calls.length;

    const restore = restoreButton();
    expect(restore).not.toBeNull();
    await user.click(restore as HTMLElement);

    expect(await screen.findByText(RESTORED)).toBeVisible();
    const sent = calls.slice(before);
    // EKO-3-14 C-6: a successful restore in the sheet reads the list behind it once.
    expect(sent).toEqual([
      { method: "POST", url: RESTORE_URL, body: undefined },
      { method: "GET", url: CUSTOMERS_URL, body: undefined },
    ]);
    expectEnteredValuesKept();
  });

  it("restore then resave: one further save sends one PUT whose body equals the refused one", async () => {
    const { calls, user } = await refusedEdit(
      inOrder(restoreFirst, { status: 200, body: savedAnswer }),
      { [`POST ${RESTORE_URL}`]: restoredAnswer },
    );
    await screen.findByText(RESTORE_FIRST);
    await user.click(offeredRestore());
    await screen.findByText(RESTORED);
    expect(puts(calls)).toHaveLength(1);

    await user.click(inForm().getByRole("button", { name: "Zapisz zmiany" }));

    expect(await screen.findByRole("heading", { level: 1, name: savedAnswer.name })).toBeVisible();
    expect(puts(calls)).toHaveLength(2);
    expect(puts(calls)[1]?.body).toEqual(puts(calls)[0]?.body);
    expect(puts(calls)[1]?.body).toEqual(enteredBody);
    expect(restores(calls)).toHaveLength(1);
    // The view shows the server's answer, not the entered values.
    expect(screen.getByText("Polna 7")).toBeVisible();
    expect(screen.queryByText(ENTERED.street)).not.toBeInTheDocument();
  });

  it("edge: a double click on the offered restore sends one POST …/restore", async () => {
    const held = deferred<CustomerReply>();
    const { calls, user } = await refusedEdit(restoreFirst, {
      [`POST ${RESTORE_URL}`]: () => held.promise,
    });
    await screen.findByText(RESTORE_FIRST);

    await user.dblClick(offeredRestore());
    held.resolve(restoredAnswer);

    await screen.findByText(RESTORED);
    expect(restores(calls)).toHaveLength(1);
    expect(puts(calls)).toHaveLength(1);
  });

  it("contrast: 409 {\"detail\":\"conflict\"} shows the generic failure, offers no restore, keeps values", async () => {
    await refusedEdit({ status: 409, body: { detail: "conflict" } });

    expect(await screen.findByText(SAVE_FAILED)).toBeVisible();
    expect(screen.queryByText(RESTORE_FIRST)).not.toBeInTheDocument();
    expect(restoreButton()).toBeNull();
    expectEnteredValuesKept();
  });

  const notRestoreFirst: [string, CustomerReply][] = [
    ['"Restore it first"', { status: 409, body: { detail: "Restore it first" } }],
    ['" restore it first"', { status: 409, body: { detail: " restore it first" } }],
    ['""', { status: 409, body: { detail: "" } }],
    ["missing", { status: 409, raw: "{}" }],
    ["not JSON", { status: 409, raw: "restore it first" }],
  ];
  for (const [label, reply] of notRestoreFirst) {
    it(`edge: a 409 whose detail is ${label} is not restore-first`, async () => {
      await refusedEdit(reply);

      expect(await screen.findByText(SAVE_FAILED)).toBeVisible();
      expect(screen.queryByText(RESTORE_FIRST)).not.toBeInTheDocument();
      expect(restoreButton()).toBeNull();
      expectEnteredValuesKept();
    });
  }

  it("edge: a 404 on the edit PUT never shows the restore-first message", async () => {
    await refusedEdit({ status: 404, body: { detail: "not found" } });

    expect(await screen.findByText("Nie znaleziono klienta.")).toBeVisible();
    expect(screen.queryByText(RESTORE_FIRST)).not.toBeInTheDocument();
    expect(restoreButton()).toBeNull();
    expectEnteredValuesKept();
  });

  it("edge: a 503 on the edit PUT never shows the restore-first message", async () => {
    await refusedEdit({ status: 503, body: { detail: "temporarily unavailable" } });

    expect(await screen.findByText(SAVE_FAILED)).toBeVisible();
    expect(screen.queryByText(RESTORE_FIRST)).not.toBeInTheDocument();
    expect(restoreButton()).toBeNull();
    expectEnteredValuesKept();
  });

  const failedRestores: [string, CustomerReply][] = [
    ["404", { status: 404, body: { detail: "not found" } }],
    ["503", { status: 503, body: { detail: "temporarily unavailable" } }],
  ];
  for (const [label, reply] of failedRestores) {
    it(`edge: a restore answered ${label} keeps every value, sends no PUT and shows the failure`, async () => {
      const { calls, user } = await refusedEdit(restoreFirst, { [`POST ${RESTORE_URL}`]: reply });
      await screen.findByText(RESTORE_FIRST);
      const before = calls.length;

      await user.click(offeredRestore());

      expect(await screen.findByText(RESTORE_FAILED)).toBeVisible();
      expect(screen.queryByText(RESTORED)).not.toBeInTheDocument();
      expect(calls.slice(before)).toEqual([{ method: "POST", url: RESTORE_URL, body: undefined }]);
      expectEnteredValuesKept();
    });
  }

  it("edge: a restore answered 200 that still says archived is not shown as success", async () => {
    const { user } = await refusedEdit(restoreFirst, {
      [`POST ${RESTORE_URL}`]: { status: 200, body: foreign },
    });
    await screen.findByText(RESTORE_FIRST);

    await user.click(offeredRestore());

    expect(await screen.findByText(RESTORE_FAILED)).toBeVisible();
    expect(screen.queryByText(RESTORED)).not.toBeInTheDocument();
    expectEnteredValuesKept();
  });

  it("floor (G-1 A): the restore-first and restore texts name no visits and no actions", async () => {
    const { user } = await refusedEdit(restoreFirst, { [`POST ${RESTORE_URL}`]: restoredAnswer });
    const shown: string[] = [];
    shown.push((await screen.findByText(RESTORE_FIRST)).textContent);
    await user.click(offeredRestore());
    shown.push((await screen.findByText(RESTORED)).textContent);

    for (const text of shown) {
      expect(text.toLowerCase()).not.toMatch(/wizyt|zada/);
    }
  });
});
