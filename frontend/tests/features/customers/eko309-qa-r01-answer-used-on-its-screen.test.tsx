import { act, screen, waitFor } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import type { CustomerRecord, CustomerSaved } from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import { mount } from "../../../src/mount";
import { register, requests, storedWith } from "../../support/customers-edit";
import {
  CUSTOMERS_URL,
  VOIVODESHIPS_URL,
  inOrder,
  stubCustomerApi,
  type CustomerReply,
  type ReplySource,
} from "../../support/customers-http";
import { SESSION_URL } from "../../support/http";
import { warmCustomerScreens } from "../../support/customers-warm";

// The form renders a short country list (EKO-1-44, support/customers-countries.ts).
vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// QA contrasts for EKO-3-09 R-01. The fix drops the create answer when the path leaves the
// created customer's screen. These tests pin the other side of that boundary: on the screen the
// create opens, the answer is still used (no by-id read, even when a read would answer with
// different values), and a later create, after an earlier answer was dropped, again opens from
// its own answer. Synthetic values (ADR-0005).
const REP_WARNING =
  "Uwaga: masz już klienta z tym samym telefonem, e-mailem albo nazwą w tej miejscowości. Klient został zapisany.";
const FIRST_ID = "a1b2c3d4-0309-4e5f-8a6b-7c8d9e0f1a01";
const SECOND_ID = "a1b2c3d4-0309-4e5f-8a6b-7c8d9e0f1a02";
const MATCHED_ID = "a1b2c3d4-0309-4e5f-8a6b-7c8d9e0f1a03";
const FIRST_URL = `${CUSTOMERS_URL}/${FIRST_ID}`;
const SECOND_URL = `${CUSTOMERS_URL}/${SECOND_ID}`;
const FIRST_NAME = "Gospodarstwo Kontrastowe";
const SECOND_NAME = "Gospodarstwo Drugie";
const ANSWER_PHONE = "+48601309311";
const READ_PHONE = "+48601309312";

const firstAnswer: CustomerRecord = storedWith({
  id: FIRST_ID,
  name: FIRST_NAME,
  contacts: [{ kind: "phone", value: ANSWER_PHONE, note: null, primary: true }],
});
// What a by-id read would answer: the same customer with another phone, so a read is visible.
const firstRead: CustomerRecord = {
  ...firstAnswer,
  contacts: [{ kind: "phone", value: READ_PHONE, note: null, primary: true }],
};
const secondAnswer: CustomerRecord = storedWith({ id: SECOND_ID, name: SECOND_NAME });
const warned = (record: CustomerRecord): CustomerSaved => ({
  ...record,
  likely_duplicates: [{ customer_id: MATCHED_ID, matched: ["phone"] }],
});
const list: CustomerReply = {
  status: 200,
  body: { items: [{ id: FIRST_ID, name: FIRST_NAME, country: "PL", archived: false }] },
};

beforeAll(warmCustomerScreens);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

let unmount: (() => void) | undefined;

afterEach(() => {
  act(() => unmount?.());
  unmount = undefined;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function session(): CustomerReply {
  const info: SessionInfo = { subject: "synthetic-staff-0309", name: "Ewa Testowa", roles: ["rep"] };
  return { status: 200, raw: JSON.stringify(info) };
}

function start(routes: Record<string, ReplySource>) {
  window.history.replaceState(null, "", "/klienci/nowy");
  const stub = stubCustomerApi({
    [`GET ${SESSION_URL}`]: session(),
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: register },
    ...routes,
  });
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
  return { ...stub, user: userEvent.setup({ delay: null }) };
}

async function createNamed(user: UserEvent, name: string) {
  // A busy machine can take longer than the default second to open the form.
  const heading = await screen.findByRole(
    "heading",
    { level: 1, name: "Nowy klient" },
    { timeout: 3000 },
  );
  // The heading takes focus in an effect that may run after it appears.
  await waitFor(() => {
    expect(heading).toHaveFocus();
  });
  await user.click(screen.getByLabelText(/^Nazwa klienta/));
  await user.paste(name);
  await user.click(screen.getByRole("button", { name: "Zapisz klienta" }));
}

describe("R-01 contrasts: the create answer is used on the screen the create opens", () => {
  it("contrast: staying on that screen shows the answer, with no by-id read even when one would answer", async () => {
    const { calls, user } = start({
      [`POST ${CUSTOMERS_URL}`]: { status: 201, body: warned(firstAnswer) },
      [`GET ${FIRST_URL}`]: { status: 200, body: firstRead },
    });
    await createNamed(user, FIRST_NAME);
    await screen.findByRole("heading", { level: 1, name: FIRST_NAME }, { timeout: 3000 });
    // Let every effect the screen queued run, so a read started after the first paint is counted.
    await act(async () => {
      await Promise.resolve();
    });

    // Checked first, so the read itself decides this test, not the warning sentence.
    expect(requests(calls, "GET", FIRST_URL)).toHaveLength(0);
    expect(screen.getByText(ANSWER_PHONE)).toBeVisible();
    expect(screen.queryByText(READ_PHONE)).not.toBeInTheDocument();
    expect(screen.getByText(REP_WARNING)).toBeVisible();
    expect(window.location.pathname).toBe(`/klienci/${FIRST_ID}`);
  });

  it("a second create, after the first answer was dropped, opens from its own answer with its warning", async () => {
    const { calls, user } = start({
      [`POST ${CUSTOMERS_URL}`]: inOrder(
        { status: 201, body: warned(firstAnswer) },
        { status: 201, body: warned(secondAnswer) },
      ),
      [`GET ${CUSTOMERS_URL}`]: list,
      [`GET ${FIRST_URL}`]: { status: 200, body: firstRead },
      [`GET ${SECOND_URL}`]: { status: 200, body: secondAnswer },
    });
    await createNamed(user, FIRST_NAME);
    await screen.findByText(REP_WARNING, {}, { timeout: 3000 });

    // Leaving the first customer's screen drops its answer (R-01).
    await user.click(screen.getByRole("button", { name: "Zamknij kartę klienta" }));
    await user.click(await screen.findByRole("link", { name: "Dodaj klienta" }));
    await createNamed(user, SECOND_NAME);
    await screen.findByRole("heading", { level: 1, name: SECOND_NAME }, { timeout: 3000 });

    expect(requests(calls, "GET", SECOND_URL)).toHaveLength(0);
    expect(screen.getByText(REP_WARNING)).toBeVisible();
    expect(window.location.pathname).toBe(`/klienci/${SECOND_ID}`);
    expect(requests(calls, "POST", CUSTOMERS_URL)).toHaveLength(2);
  });
});
