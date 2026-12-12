import { act, screen, waitFor } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import type { CustomerRecord, CustomerSaved } from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import { mount } from "../../../src/mount";
import { inForm, register, requests, storedWith } from "../../support/customers-edit";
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

// EKO-3-09 R-01: the create answer and its warning are used once, on the screen the create opens.
// A later visit to that customer reads it by id, so neither a stale record nor an old warning is
// shown, and an edit cannot start from values a later edit replaced. Synthetic values (ADR-0005).
const REP_WARNING =
  "Uwaga: masz już klienta z tym samym telefonem, e-mailem albo nazwą w tej miejscowości. Klient został zapisany.";
const SAVED_ID = "8d9e0f1a-2b3c-4d4e-9f5a-6b7c8d9e0f1a";
const MATCHED_ID = "9e0f1a2b-3c4d-4e5f-8a6b-7c8d9e0f1a2b";
const SAVED_URL = `${CUSTOMERS_URL}/${SAVED_ID}`;
const MATCHED_URL = `${CUSTOMERS_URL}/${MATCHED_ID}`;
const NAME = "Gospodarstwo Ponowne";
const FIRST_PHONE = "+48601309301";
const LATER_PHONE = "+48601309302";

const asCreated: CustomerRecord = storedWith({
  id: SAVED_ID,
  name: NAME,
  contacts: [{ kind: "phone", value: FIRST_PHONE, note: null, primary: true }],
});
const asEdited: CustomerRecord = {
  ...asCreated,
  contacts: [{ kind: "phone", value: LATER_PHONE, note: null, primary: true }],
};
const warnedCreate: CustomerSaved = {
  ...asCreated,
  likely_duplicates: [{ customer_id: MATCHED_ID, matched: ["phone"] }],
};
const matched: CustomerRecord = storedWith({ id: MATCHED_ID, name: "Gospodarstwo Starsze" });
const list: CustomerReply = {
  status: 200,
  body: { items: [{ id: SAVED_ID, name: NAME, country: "PL", archived: false }] },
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

async function createWarned(routes: Record<string, ReplySource>) {
  window.history.replaceState(null, "", "/klienci/nowy");
  const stub = stubCustomerApi({
    [`GET ${SESSION_URL}`]: session(),
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: register },
    [`POST ${CUSTOMERS_URL}`]: { status: 201, body: warnedCreate },
    ...routes,
  });
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
  const user = userEvent.setup({ delay: null });
  const heading = await screen.findByRole("heading", { level: 1, name: "Nowy klient" });
  // The heading takes focus in an effect that may run after it appears; typing before that
  // lands the paste on the heading and leaves the name empty.
  await waitFor(() => {
    expect(heading).toHaveFocus();
  });
  await user.click(screen.getByLabelText(/^Nazwa klienta/));
  await user.paste(NAME);
  await user.click(inForm().getByRole("button", { name: "Zapisz klienta" }));
  await screen.findByText(REP_WARNING);
  return { ...stub, user };
}

async function editOnce(user: UserEvent) {
  await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
  await screen.findByRole("heading", { level: 1, name: "Edytuj klienta" });
  await user.click(inForm().getByRole("button", { name: "Zapisz zmiany" }));
  await screen.findByText("Zapisano zmiany.");
}

describe("R-01: a reopened customer is read by id, never shown from its create answer", () => {
  it("create, edit, back to the list and reopen: the stored record, no old warning", async () => {
    const { calls, user } = await createWarned({
      [`PUT ${SAVED_URL}`]: { status: 200, body: asEdited },
      [`GET ${CUSTOMERS_URL}`]: list,
      [`GET ${SAVED_URL}`]: { status: 200, body: asEdited },
    });
    expect(requests(calls, "GET", SAVED_URL)).toHaveLength(0);
    await editOnce(user);
    expect(screen.getByText(LATER_PHONE)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Zamknij kartę klienta" }));
    await user.click(await screen.findByRole("link", { name: NAME }));

    expect(await screen.findByText(LATER_PHONE)).toBeVisible();
    expect(screen.queryByText(FIRST_PHONE)).not.toBeInTheDocument();
    expect(screen.queryByText(REP_WARNING)).not.toBeInTheDocument();
    expect(requests(calls, "GET", SAVED_URL).length).toBeGreaterThan(0);
  });

  it("an edit started after reopening sends the stored values, not the create answer's", async () => {
    const { calls, user } = await createWarned({
      [`PUT ${SAVED_URL}`]: inOrder(
        { status: 200, body: asEdited },
        { status: 200, body: asEdited },
      ),
      [`GET ${CUSTOMERS_URL}`]: list,
      [`GET ${SAVED_URL}`]: { status: 200, body: asEdited },
    });
    await editOnce(user);
    await user.click(screen.getByRole("button", { name: "Zamknij kartę klienta" }));
    await user.click(await screen.findByRole("link", { name: NAME }));
    await screen.findByText(LATER_PHONE);

    await editOnce(user);

    const puts = requests(calls, "PUT", SAVED_URL);
    expect(puts).toHaveLength(2);
    expect(puts[1]?.body).toMatchObject({
      contacts: [{ kind: "phone", value: LATER_PHONE, note: null, primary: true }],
    });
  });

  it("following the duplicate link and going back reads the customer, without the old warning", async () => {
    const { calls, user } = await createWarned({
      [`GET ${MATCHED_URL}`]: { status: 200, body: matched },
      [`GET ${SAVED_URL}`]: { status: 200, body: asEdited },
    });
    await user.click(screen.getByRole("link", { name: "Otwórz klienta 1: ten sam telefon" }));
    await screen.findByRole("heading", { level: 1, name: matched.name });

    act(() => {
      window.history.back();
    });

    expect(await screen.findByText(LATER_PHONE)).toBeVisible();
    expect(window.location.pathname).toBe(`/klienci/${SAVED_ID}`);
    expect(screen.queryByText(REP_WARNING)).not.toBeInTheDocument();
    expect(requests(calls, "GET", SAVED_URL).length).toBeGreaterThan(0);
  });
});
