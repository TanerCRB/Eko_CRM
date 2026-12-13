import { act, screen, waitFor, within } from "@testing-library/react";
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
  deferred,
  stubCustomerApi,
  type CustomerReply,
  type RecordedCall,
  type ReplySource,
} from "../../support/customers-http";
import { SESSION_URL } from "../../support/http";
import { warmCustomerScreens } from "../../support/customers-warm";

// The form renders a short country list (EKO-1-44, support/customers-countries.ts).
vi.mock("../../../src/api/countries", async (importOriginal) =>
  (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()),
);

// EKO-3-09 K-07 (G-6, G-8 A, G-10 A, A-6 A): a warned create or edit completes as today on the
// saved customer's screen, which shows the G-6 sentence and one link per entry the answer names.
// The server decides the warning (K-01..K-04); the session's roles pick only the sentence.
// Synthetic values only (ADR-0005); phone numbers carry no separators.
const REP_WARNING =
  "Uwaga: masz już klienta z tym samym telefonem, e-mailem albo nazwą w tej miejscowości. Klient został zapisany.";
const MANAGER_WARNING =
  "Uwaga: w firmie jest już klient z tym samym telefonem, e-mailem albo nazwą w tej miejscowości. Klient został zapisany.";
const SAVE_FAILED = "Nie udało się zapisać klienta. Spróbuj ponownie.";
const SAVED_NOTICE = "Zapisano zmiany.";

const SAVED_ID = "5a6b7c8d-9e0f-4a1b-8c2d-3e4f5a6b7c8d";
const MATCHED_ID = "6b7c8d9e-0f1a-4b2c-9d3e-4f5a6b7c8d9e";
const OTHER_MATCHED_ID = "7c8d9e0f-1a2b-4c3d-8e4f-5a6b7c8d9e0f";
const SAVED_URL = `${CUSTOMERS_URL}/${SAVED_ID}`;
const NAME = "Gospodarstwo Bliźniacze";
const STORED_PHONE = "+48601309202";

const savedRecord: CustomerRecord = storedWith({
  id: SAVED_ID,
  name: NAME,
  contacts: [{ kind: "phone", value: STORED_PHONE, note: null, primary: true }],
});
const matchedRecord: CustomerRecord = storedWith({
  id: MATCHED_ID,
  name: "Gospodarstwo Wcześniejsze",
  contacts: [],
});

const twoEntries: CustomerSaved = {
  ...savedRecord,
  likely_duplicates: [
    { customer_id: MATCHED_ID, matched: ["phone", "name_and_town"] },
    { customer_id: OTHER_MATCHED_ID, matched: ["email"] },
  ],
};
const oneEntry: CustomerSaved = {
  ...savedRecord,
  likely_duplicates: [{ customer_id: MATCHED_ID, matched: ["phone"] }],
};

// The answer's entry, as its link names it: position, then the rules it matched.
const LINK_PHONE_AND_NAME = "Otwórz klienta 1: ten sam telefon, ta sama nazwa w tej miejscowości";
const LINK_EMAIL = "Otwórz klienta 2: ten sam e-mail";
const LINK_PHONE = "Otwórz klienta 1: ten sam telefon";

function warnedRaw(field: string): CustomerReply {
  return {
    status: 201,
    raw: JSON.stringify(savedRecord).replace(/}$/, `,"likely_duplicates":${field}}`),
  };
}

beforeAll(warmCustomerScreens);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  localStorage.clear();
  sessionStorage.clear();
});

let unmount: (() => void) | undefined;

afterEach(() => {
  act(() => unmount?.());
  unmount = undefined;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

type Roles = SessionInfo["roles"];
const REP: Roles = ["rep"];
const MANAGER_AND_REP: Roles = ["rep", "manager"];
const MANAGER_ONLY: Roles = ["manager"];

function sessionReply(roles: Roles): CustomerReply {
  const info: SessionInfo = { subject: "synthetic-staff-0309", name: "Ewa Testowa", roles };
  return { status: 200, raw: JSON.stringify(info) };
}

function mountAt(path: string, roles: Roles, routes: Record<string, ReplySource>) {
  window.history.replaceState(null, "", path);
  const stub = stubCustomerApi({
    [`GET ${SESSION_URL}`]: sessionReply(roles),
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: register },
    ...routes,
  });
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
  return stub;
}

const posts = (calls: readonly RecordedCall[]) => requests(calls, "POST", CUSTOMERS_URL);
const puts = (calls: readonly RecordedCall[]) => requests(calls, "PUT", SAVED_URL);

async function fillNewCustomer(user: UserEvent) {
  const heading = await screen.findByRole("heading", { level: 1, name: "Nowy klient" });
  // The heading takes focus in an effect that may run after it appears; typing before that
  // lands the paste on the heading and leaves the name empty.
  await waitFor(() => {
    expect(heading).toHaveFocus();
  });
  await user.click(screen.getByLabelText(/^Nazwa klienta/));
  await user.paste(NAME);
}

async function warnedCreate(roles: Roles, post: ReplySource, routes: Record<string, ReplySource> = {}) {
  const stub = mountAt("/klienci/nowy", roles, { [`POST ${CUSTOMERS_URL}`]: post, ...routes });
  const user = userEvent.setup({ delay: null });
  await fillNewCustomer(user);
  await user.click(screen.getByRole("button", { name: "Zapisz klienta" }));
  return { ...stub, user };
}

async function warnedEdit(roles: Roles, put: ReplySource) {
  const stub = mountAt(`/klienci/${SAVED_ID}`, roles, {
    [`GET ${SAVED_URL}`]: { status: 200, body: savedRecord },
    [`PUT ${SAVED_URL}`]: put,
  });
  const user = userEvent.setup({ delay: null });
  await screen.findByRole("heading", { level: 1, name: NAME });
  await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
  await screen.findByRole("heading", { level: 1, name: "Edytuj klienta" });
  await user.click(screen.getByRole("button", { name: "Zapisz zmiany" }));
  return { ...stub, user };
}

function duplicateLinks() {
  return screen.queryAllByRole("link", { name: /^Otwórz klienta \d+/ });
}

function expectNoWarning() {
  expect(screen.queryByText(REP_WARNING)).not.toBeInTheDocument();
  expect(screen.queryByText(MANAGER_WARNING)).not.toBeInTheDocument();
  expect(duplicateLinks()).toEqual([]);
}

function expectOnTheSavedScreen() {
  expect(screen.getByRole("heading", { level: 1, name: NAME })).toBeVisible();
  expect(window.location.pathname).toBe(`/klienci/${SAVED_ID}`);
  expect(screen.getByText(STORED_PHONE)).toBeVisible();
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  expect(screen.queryByText(SAVE_FAILED)).not.toBeInTheDocument();
}

// Nothing of either customer may outlive the page: no history entry state, no query or fragment,
// a path holding one customer id at most, no stored value (ADR-0005, the user's browser).
function expectNothingOutsidePageMemory() {
  expect(window.history.state).toBeNull();
  const location = new URL(window.location.href);
  expect(location.search).toBe("");
  expect(location.hash).toBe("");
  expect(location.pathname).toMatch(/^\/klienci\/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/);
  expect(decodeURIComponent(location.href)).not.toContain(NAME);
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
}

describe("K-07 G-10 A: a warned create completes on the new customer's screen", () => {
  it("a rep's warned create shows the rep sentence, the stored values and a link per entry (G-8 A)", async () => {
    const { calls } = await warnedCreate(REP, { status: 201, body: twoEntries });

    expect(await screen.findByText(REP_WARNING)).toBeVisible();
    expectOnTheSavedScreen();
    expect(screen.queryByText(MANAGER_WARNING)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: LINK_PHONE_AND_NAME })).toHaveAttribute(
      "href",
      `/klienci/${MATCHED_ID}`,
    );
    expect(screen.getByRole("link", { name: LINK_EMAIL })).toHaveAttribute(
      "href",
      `/klienci/${OTHER_MATCHED_ID}`,
    );
    expect(duplicateLinks()).toHaveLength(2);
    expect(posts(calls)).toHaveLength(1);
    expect(requests(calls, "GET", SAVED_URL)).toHaveLength(0);
  });

  const managers: [string, Roles][] = [
    ["manager and rep", MANAGER_AND_REP],
    ["manager only", MANAGER_ONLY],
  ];
  for (const [label, roles] of managers) {
    it(`a ${label} session's warned create shows the manager sentence and the link`, async () => {
      await warnedCreate(roles, { status: 201, body: oneEntry });

      expect(await screen.findByText(MANAGER_WARNING)).toBeVisible();
      expectOnTheSavedScreen();
      expect(screen.queryByText(REP_WARNING)).not.toBeInTheDocument();
      expect(screen.getByRole("link", { name: LINK_PHONE })).toHaveAttribute(
        "href",
        `/klienci/${MATCHED_ID}`,
      );
    });
  }

  it("contrast: an answer without the field, as an older backend sends, is today's flow", async () => {
    const { calls } = await warnedCreate(MANAGER_AND_REP, { status: 201, body: savedRecord });

    await screen.findByRole("heading", { level: 1, name: NAME });
    expectOnTheSavedScreen();
    expectNoWarning();
    expect(posts(calls)).toHaveLength(1);
  });

  it("edge: a warning field the SPA cannot read keeps the save a success", async () => {
    await warnedCreate(REP, warnedRaw('"phone"'));

    await screen.findByRole("heading", { level: 1, name: NAME });
    expectOnTheSavedScreen();
    expectNoWarning();
  });

  it("edge: entries the SPA cannot read keep the sentence and give no link", async () => {
    await warnedCreate(REP, warnedRaw('[{"customer_id":"not-a-customer","matched":["phone"]},7]'));

    expect(await screen.findByText(REP_WARNING)).toBeVisible();
    expectOnTheSavedScreen();
    expect(duplicateLinks()).toEqual([]);
  });

  it("edge: a double click on save answered with a warning sends one create", async () => {
    const held = deferred<CustomerReply>();
    const { calls } = mountAt("/klienci/nowy", REP, { [`POST ${CUSTOMERS_URL}`]: () => held.promise });
    const user = userEvent.setup({ delay: null });
    await fillNewCustomer(user);

    await user.dblClick(screen.getByRole("button", { name: "Zapisz klienta" }));
    held.resolve({ status: 201, body: oneEntry });

    expect(await screen.findByText(REP_WARNING)).toBeVisible();
    expect(posts(calls)).toHaveLength(1);
  });

  it("the warning stays in page memory: nothing in history state, the location or storage", async () => {
    await warnedCreate(MANAGER_AND_REP, { status: 201, body: twoEntries });

    expect(await screen.findByText(MANAGER_WARNING)).toBeVisible();
    expectNothingOutsidePageMemory();
  });

  it("following a link opens the matched customer by id, without the warning", async () => {
    const { calls, user } = await warnedCreate(REP, { status: 201, body: oneEntry }, {
      [`GET ${CUSTOMERS_URL}/${MATCHED_ID}`]: { status: 200, body: matchedRecord },
    });
    await user.click(await screen.findByRole("link", { name: LINK_PHONE }));

    expect(
      await screen.findByRole("heading", { level: 1, name: matchedRecord.name }),
    ).toBeVisible();
    expect(window.location.pathname).toBe(`/klienci/${MATCHED_ID}`);
    expectNoWarning();
    expectNothingOutsidePageMemory();
    // StrictMode runs the read effect twice; every request naming X is its by-id read.
    const naming = calls.filter((call) => call.url.includes(MATCHED_ID));
    expect(naming.length).toBeGreaterThan(0);
    expect(naming).toEqual(requests(calls, "GET", `${CUSTOMERS_URL}/${MATCHED_ID}`));
  });

  it("edge: a reload of the saved customer's screen no longer shows the warning (accepted)", async () => {
    await warnedCreate(REP, { status: 201, body: oneEntry });
    await screen.findByText(REP_WARNING);
    act(() => unmount?.());
    unmount = undefined;

    mountAt(`/klienci/${SAVED_ID}`, REP, { [`GET ${SAVED_URL}`]: { status: 200, body: savedRecord } });

    await screen.findByRole("heading", { level: 1, name: NAME });
    expectNoWarning();
  });

  it("edge: markup in the stored values stays text on the warned screen", async () => {
    const markup = '<img src="x" onerror="globalThis.injected=1">Gospodarstwo';
    const body: CustomerSaved = { ...oneEntry, name: markup, town: "<b>Zielonka</b>" };
    await warnedCreate(REP, { status: 201, body });

    expect(await screen.findByRole("heading", { level: 1, name: markup })).toBeVisible();
    expect(screen.getByText(REP_WARNING)).toBeVisible();
    expect(screen.getByText("<b>Zielonka</b>")).toBeVisible();
    expect(document.querySelector("img[src='x'], b")).toBeNull();
  });
});

describe("K-07 G-10 A: a warned edit completes on the customer's view", () => {
  it("a rep's warned edit returns to the view with the saved notice, the sentence and the link", async () => {
    const { calls } = await warnedEdit(REP, { status: 200, body: oneEntry });

    expect(await screen.findByText(REP_WARNING)).toBeVisible();
    expectOnTheSavedScreen();
    expect(screen.getByText(SAVED_NOTICE)).toBeVisible();
    expect(screen.getByRole("link", { name: LINK_PHONE })).toHaveAttribute(
      "href",
      `/klienci/${MATCHED_ID}`,
    );
    expect(puts(calls)).toHaveLength(1);
    expectNothingOutsidePageMemory();
  });

  it("a manager's warned edit shows the manager sentence and every entry's link", async () => {
    await warnedEdit(MANAGER_ONLY, { status: 200, body: twoEntries });

    expect(await screen.findByText(MANAGER_WARNING)).toBeVisible();
    expect(screen.getByRole("link", { name: LINK_PHONE_AND_NAME })).toBeVisible();
    expect(screen.getByRole("link", { name: LINK_EMAIL })).toBeVisible();
  });

  it("contrast: an edit answered without the field is today's flow", async () => {
    await warnedEdit(MANAGER_AND_REP, { status: 200, body: savedRecord });

    expect(await screen.findByText(SAVED_NOTICE)).toBeVisible();
    expectOnTheSavedScreen();
    expectNoWarning();
  });

  it("edge: an edit whose warning field cannot be read is still saved", async () => {
    await warnedEdit(REP, {
      status: 200,
      raw: JSON.stringify(savedRecord).replace(/}$/, ',"likely_duplicates":null}'),
    });

    expect(await screen.findByText(SAVED_NOTICE)).toBeVisible();
    expectOnTheSavedScreen();
    expectNoWarning();
  });

  it("edge: a double click on save answered with a warning sends one edit", async () => {
    const held = deferred<CustomerReply>();
    const user = userEvent.setup({ delay: null });
    const { calls } = mountAt(`/klienci/${SAVED_ID}`, REP, {
      [`GET ${SAVED_URL}`]: { status: 200, body: savedRecord },
      [`PUT ${SAVED_URL}`]: () => held.promise,
    });
    await screen.findByRole("heading", { level: 1, name: NAME });
    await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
    await screen.findByRole("heading", { level: 1, name: "Edytuj klienta" });

    await user.dblClick(screen.getByRole("button", { name: "Zapisz zmiany" }));
    held.resolve({ status: 200, body: oneEntry });

    expect(await screen.findByText(REP_WARNING)).toBeVisible();
    expect(puts(calls)).toHaveLength(1);
  });

  it("edge: the next edit answered without a match clears the warning", async () => {
    const answers: CustomerReply[] = [
      { status: 200, body: oneEntry },
      { status: 200, body: savedRecord },
    ];
    const { user } = await warnedEdit(REP, () => {
      const next = answers.shift();
      return next === undefined ? Promise.reject(new Error("no answer")) : Promise.resolve(next);
    });
    await screen.findByText(REP_WARNING);

    await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
    await screen.findByRole("heading", { level: 1, name: "Edytuj klienta" });
    await user.click(screen.getByRole("button", { name: "Zapisz zmiany" }));

    expect(await screen.findByText(SAVED_NOTICE)).toBeVisible();
    expectNoWarning();
  });
});

describe("K-07: the links come from the answer, never from the session's roles", () => {
  it("a manager session given an answer without entries shows no link", async () => {
    await warnedCreate(MANAGER_AND_REP, warnedRaw("[]"));

    await screen.findByRole("heading", { level: 1, name: NAME });
    expect(duplicateLinks()).toEqual([]);
    expectNoWarning();
  });

  it("contrast: a rep session given an answer with an entry shows its link (G-8 A)", async () => {
    await warnedCreate(REP, { status: 201, body: oneEntry });

    const warning = await screen.findByRole("region", { name: REP_WARNING });
    expect(within(warning).getByRole("link", { name: LINK_PHONE })).toHaveAttribute(
      "href",
      `/klienci/${MATCHED_ID}`,
    );
  });
});
