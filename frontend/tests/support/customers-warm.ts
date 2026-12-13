import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createElement } from "react";
import { vi } from "vitest";
import { App } from "../../src/App";
import type { CustomerRecord } from "../../src/api/customers";
import {
  idOf,
  listOf,
  listReads,
  mountAt,
  NO_NOTES,
  OWNER,
  recordOf,
  REGISTER,
  searchBox,
  stateButton,
  stubSheetApp,
  summary,
  unmountApp,
  CUSTOMERS_URL as SHEET_CUSTOMERS_URL,
  VOIVODESHIPS_URL as SHEET_VOIVODESHIPS_URL,
} from "./customer-sheet";
import { LISTED, contact, contactGroups, form, inForm, register, stored, storedWith } from "./customers-edit";
import { enter, replace } from "./customers-fields";
import { CUSTOMERS_URL, VOIVODESHIPS_URL, inOrder, stubCustomerApi } from "./customers-http";

// EKO-1-44: the first render of a customer screen in a fresh test process pays for loading the
// screens, the stylesheet and the form code, and for running all of it cold. Paid inside a test it
// eats that test's one-second waits and its 5 s; paid here, in a hook, it is nobody's assertion
// budget. The waits below have no time of their own: the hook's budget bounds them, and none asserts.
async function until(found: () => unknown) {
  for (let turn = 0; turn < 2000 && !found(); turn += 1) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  if (!found()) {
    throw new Error("the warm-up screen never appeared");
  }
}

const heading = (name: string) => () => screen.queryByRole("heading", { level: 1, name });

async function mountCustomer(record: CustomerRecord) {
  window.history.replaceState(null, "", `/klienci/${record.id}`);
  stubCustomerApi({
    [`GET ${CUSTOMERS_URL}/${record.id}`]: { status: 200, body: record },
    [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: register },
  });
  render(createElement(App));
  await until(heading(record.name));
  const user = userEvent.setup({ delay: null });
  await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
  await until(heading("Edytuj klienta"));
  return user;
}

function leave() {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
}

// Opens one customer's detail screen and its edit form, and leaves no stub, mount or URL behind.
export async function warmCustomerScreens() {
  await import("../../src/features/Klienci");
  try {
    const user = await mountCustomer(stored);
    await replace(user, form.name(), `${stored.name} 2`);
  } finally {
    leave();
  }
}

// EKO-1-44: the same for the customers screen with the side sheet (EKO-3-14): the list, a record in
// the sheet, its notes and its edit form, mounted with the sheet tests' providers. It goes in by its
// address, so it pushes no history entry, and leaves no stub, mount or URL behind.
export async function warmSheetScreens() {
  await import("../../src/features/Klienci");
  const id = idOf(999);
  const name = "Rozgrzewka";
  const user = userEvent.setup({ delay: null });
  try {
    stubSheetApp(["rep"], { "||": listOf(summary(id, name)) }, {
      [`GET ${SHEET_CUSTOMERS_URL}/${id}`]: { status: 200, body: recordOf(id, name) },
      [`GET ${SHEET_CUSTOMERS_URL}/${id}/notes`]: NO_NOTES,
      [`GET ${SHEET_VOIVODESHIPS_URL}`]: { status: 200, body: REGISTER },
    });
    mountAt(`/klienci/${id}`);
    await until(() => screen.queryByRole("link", { name }));
    await until(() => screen.queryByRole("button", { name: "Pokaż notatki" }));
    await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));
    await until(() => screen.queryByRole("textbox", { name: /Nowa notatka/ }));
    await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
    await until(heading("Edytuj klienta"));
    await replace(user, screen.getByLabelText(/^Nazwa klienta/), `${name} 2`);
  } finally {
    unmountApp();
  }
}

// Moves the location the way Back and Forward do: the address is replaced and popstate fired, so
// the screen follows it and no history entry is pushed.
function stepTo(path: string) {
  act(() => {
    window.history.replaceState(null, "", path);
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
}

// EKO-1-44: the same for the manager's list controls the walk tests drive before their claims: a
// term sent with Enter, the state filter, the owner picked, a row ticked, the sheet opened and
// closed by a location step, and an archive and a restore in it with the list re-read behind each.
// Its own hook, so the sheet warm-up's budget is not shared; it pushes no history entry and leaves
// no stub, mount or URL behind.
export async function warmSheetList() {
  await import("../../src/features/Klienci");
  const id = idOf(997);
  const name = "Rozgrzewka Lista";
  const row = summary(id, name);
  const term = "Rozgrzewka";
  const scoped = `${term}|${OWNER.subject}|archived`;
  const user = userEvent.setup({ delay: null });
  try {
    const { calls } = stubSheetApp(
      ["manager"],
      {
        "||": listOf(row),
        [`${term}||`]: listOf(row),
        [`${term}||archived`]: listOf(row),
        [scoped]: listOf(row),
      },
      {
        [`GET ${SHEET_CUSTOMERS_URL}/${id}`]: { status: 200, body: recordOf(id, name) },
        [`POST ${SHEET_CUSTOMERS_URL}/${id}/archive`]: { status: 200, body: recordOf(id, name, { archived: true }) },
        [`POST ${SHEET_CUSTOMERS_URL}/${id}/restore`]: { status: 200, body: recordOf(id, name) },
      },
    );
    const reads = () => listReads(calls).length;
    mountAt("/klienci");
    await until(() => screen.queryByRole("link", { name }));
    await enter(user, searchBox(), term);
    await user.keyboard("{Enter}");
    await until(() => reads() > 1);
    await user.click(stateButton("Archiwum"));
    await until(() => reads() > 2);
    await until(() => {
      const select = screen.queryByRole("combobox", { name: "Opiekun klienta" });
      return select === null ? null : within(select).queryByRole("option", { name: OWNER.name });
    });
    await user.selectOptions(screen.getByRole("combobox", { name: "Opiekun klienta" }), OWNER.subject);
    await until(() => reads() > 3);
    await until(() => screen.queryByRole("checkbox", { name: `Zaznacz: ${name}` }));
    await user.click(screen.getByRole("checkbox", { name: `Zaznacz: ${name}` }));
    stepTo(`/klienci/${id}`);
    await until(() => screen.queryByRole("button", { name: "Archiwizuj klienta" }));
    await user.click(screen.getByRole("button", { name: "Archiwizuj klienta" }));
    await until(() => screen.queryByRole("dialog", { name: "Zarchiwizować tego klienta?" }));
    const confirm = screen.getByRole("dialog", { name: "Zarchiwizować tego klienta?" });
    await user.click(within(confirm).getByRole("button", { name: "Archiwizuj klienta" }));
    await until(() => screen.queryByRole("button", { name: "Przywróć klienta" }));
    await user.click(screen.getByRole("button", { name: "Przywróć klienta" }));
    await until(() => screen.queryByRole("button", { name: "Archiwizuj klienta" }));
    stepTo("/klienci");
    await until(() => screen.queryByRole("dialog") === null);
  } finally {
    unmountApp();
  }
}

// EKO-1-44: the same for the edit form's whole round trip the K-07 refusal tests drive in every
// test: a foreign customer moved to Poland, so the region selects fill in, every field and contact
// changed, and two saves refused, once for the whole form and once at the tax-ID field. Its own
// hook, so the screen warm-up's budget is not shared; it leaves no stub, mount or URL behind.
export async function warmCustomerForm() {
  await import("../../src/features/Klienci");
  const record = storedWith({
    name: "Rozgrzewka Formularz",
    country: "DE",
    voivodeship: null,
    county: null,
    tax_id: "DE-Rozgrzewka 1",
  });
  const user = userEvent.setup({ delay: null });
  try {
    window.history.replaceState(null, "", `/klienci/${record.id}`);
    stubCustomerApi({
      [`GET ${CUSTOMERS_URL}`]: { status: 200, body: { items: [LISTED] } },
      [`GET ${CUSTOMERS_URL}/${record.id}`]: { status: 200, body: record },
      [`GET ${VOIVODESHIPS_URL}`]: { status: 200, body: register },
      [`PUT ${CUSTOMERS_URL}/${record.id}`]: inOrder(
        { status: 409, body: { detail: "restore it first" } },
        { status: 409, body: { detail: "a customer with this NIP already exists - contact your manager" } },
      ),
    });
    render(createElement(App));
    await until(heading(record.name));
    await user.click(screen.getByRole("button", { name: "Edytuj dane" }));
    await until(heading("Edytuj klienta"));
    await user.selectOptions(form.country(), "PL");
    await until(() => inForm().queryByRole("option", { name: "podlaskie" }));
    await user.selectOptions(form.voivodeship(), "podlaskie");
    await until(() => inForm().queryByRole("option", { name: "bielski" }));
    await user.selectOptions(form.county(), "bielski");
    await replace(user, form.name(), `${record.name} 2`);
    await replace(user, form.street(), "Rozgrzewkowa 1");
    const [first, second] = contactGroups();
    if (first === undefined || second === undefined) {
      throw new Error("the warm-up record shows fewer than two contacts");
    }
    await user.selectOptions(contact.kind(first), "email");
    await replace(user, contact.value(first), "rozgrzewka@example.invalid");
    await replace(user, contact.note(second), "");
    await user.click(contact.primary(second));
    const save = () => inForm().getByRole("button", { name: "Zapisz zmiany" });
    await user.click(save());
    await until(() => document.querySelector(".form-alert"));
    await user.click(save());
    await until(() => document.querySelector('[aria-invalid="true"]'));
  } finally {
    leave();
  }
}
