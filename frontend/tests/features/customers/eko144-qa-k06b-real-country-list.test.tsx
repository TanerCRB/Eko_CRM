import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { countryOptions } from "../../../src/api/countries";
import type { ValidationProblem } from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import type { VoivodeshipList } from "../../../src/api/reference";
import {
  CUSTOMERS_URL,
  stubCustomerApi,
  VOIVODESHIPS_URL,
  type CustomerReply,
} from "../../support/customers-http";
import { enter } from "../../support/customers-fields";
import { warmCustomerScreens } from "../../support/customers-warm";

// QA, EKO-1-44 K-06 (b): since A-01 every form test renders a three-country double
// (support/customers-countries.ts), so no form test saw the real list any more. This file does not
// mock `api/countries`: the create form renders the real `countryOptions()`, whose length is read,
// never hard-coded. Options are read through `select.options`, not by role: computing 249
// accessible names in jsdom costs seconds. Synthetic values throughout (ADR-0005).

const label = {
  name: /^Nazwa klienta/,
  country: /^Kraj/,
  voivodeship: /^Województwo/,
  county: /^Powiat/,
};
const NOT_SELECTED = "Nie wybrano";
const COUNTRY_INVALID = "Wybierz kraj z listy.";

const register: VoivodeshipList = {
  as_of: "2026-01-01",
  voivodeships: [
    { name: "podlaskie", counties: ["bielski", "hajnowski"] },
    { name: "mazowieckie", counties: ["warszawski zachodni", "Warszawa"] },
  ],
};
const registerReply: CustomerReply = { status: 200, body: register };

function stub(post?: CustomerReply) {
  return stubCustomerApi({
    [`GET ${CUSTOMERS_URL}`]: { status: 200, body: { items: [] } },
    [`GET ${VOIVODESHIPS_URL}`]: registerReply,
    ...(post === undefined ? {} : { [`POST ${CUSTOMERS_URL}`]: post }),
  });
}

async function openForm() {
  const user = userEvent.setup({ delay: null });
  render(<App />);
  await screen.findByRole("heading", { level: 1, name: "Nowy klient" });
  return user;
}

function countrySelect(): HTMLSelectElement {
  const select = screen.getByLabelText(label.country);
  if (!(select instanceof HTMLSelectElement)) {
    throw new Error("the country field is not a select");
  }
  return select;
}

function offered(select: HTMLSelectElement): [string, string][] {
  return Array.from(select.options, (option) => [option.value, option.text]);
}

beforeAll(warmCustomerScreens);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.history.replaceState(null, "", "/klienci/nowy");
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("QA EKO-1-44 K-06 (b): the customer form with the real country list", () => {
  it("offers every entry of countryOptions() in its order, with its values and labels, and PL selected on create", async () => {
    stub();
    await openForm();
    const expected = countryOptions().map(({ code, name }): [string, string] => [code, name]);

    // The list itself carries Polish diacritics, so the equality below covers them.
    expect(expected.some(([, name]) => /[ąćęłńóśźż]/i.test(name))).toBe(true);
    expect(offered(countrySelect())).toEqual(expected);
    expect(countrySelect().options).toHaveLength(countryOptions().length);
    expect(countrySelect()).toHaveValue("PL");
    expect(countrySelect().selectedOptions[0]?.text).toBe("Polska");
  });

  it("keeps DE selected and the regional fields hidden after another field changes; PL brings them back", async () => {
    stub();
    const user = await openForm();
    await waitFor(() => {
      expect(screen.getByLabelText(label.voivodeship)).toBeEnabled();
    });

    await user.selectOptions(countrySelect(), "DE");
    await enter(user, screen.getByLabelText(label.name), "Gospodarstwo Krajowe");

    expect(countrySelect()).toHaveValue("DE");
    expect(countrySelect().selectedOptions[0]?.text).toBe("Niemcy");
    expect(screen.queryByLabelText(label.voivodeship)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(label.county)).not.toBeInTheDocument();

    await user.selectOptions(countrySelect(), "PL");

    expect(countrySelect()).toHaveValue("PL");
    const voivodeship = screen.getByLabelText(label.voivodeship);
    if (!(voivodeship instanceof HTMLSelectElement)) {
      throw new Error("the voivodeship field is not a select");
    }
    expect(offered(voivodeship)).toEqual([
      ["", NOT_SELECTED],
      ["podlaskie", "podlaskie"],
      ["mazowieckie", "mazowieckie"],
    ]);
    expect(screen.getByLabelText(label.county)).toBeVisible();
  });

  it("marks the country select invalid with an alert when the server rejects the country; not before", async () => {
    const body: ValidationProblem = {
      detail: [{ type: "value_error", loc: ["body", "country"], msg: "synthetic" }],
    };
    stub({ status: 422, body });
    const user = await openForm();
    await enter(user, screen.getByLabelText(label.name), "Gospodarstwo Krajowe");

    expect(countrySelect()).not.toHaveAttribute("aria-invalid");
    expect(screen.queryByRole("alert")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Zapisz klienta" }));

    await screen.findByText("Nie zapisano klienta. Popraw zaznaczone pola.");
    expect(countrySelect()).toHaveAttribute("aria-invalid", "true");
    expect(countrySelect()).toHaveAccessibleDescription(COUNTRY_INVALID);
    expect(screen.getByText(COUNTRY_INVALID)).toHaveAttribute("role", "alert");
    expect(offered(countrySelect())).toHaveLength(countryOptions().length);
  });
});
