import { describe, expect, it } from "vitest";
import * as actual from "../../../src/api/countries";
import { FORM_TEST_COUNTRIES, withFormTestCountries } from "../../support/customers-countries";

// EKO-1-44: the form tests render the country select from a short list, because the real one's 249
// options are rebuilt on every keystroke in development mode and are about half of a form test's
// work. The double must keep what the tests rely on and change nothing else.

describe("EKO-1-44: the country list the form tests render", () => {
  const double = withFormTestCountries(actual);

  it("holds every country a customer test selects or shows, in the real list's shape", () => {
    const codes = double.countryOptions().map((option) => option.code);

    expect(codes).toEqual(expect.arrayContaining(["PL", "DE"]));
    expect(double.countryOptions().find((option) => option.code === "DE")).toEqual({
      code: "DE",
      name: "Niemcy",
    });
  });

  it("is a strict subset of the real list, listed by the codes the double names", () => {
    const real = actual.countryOptions();

    expect(double.countryOptions().map((option) => option.code)).toEqual(
      real.map((option) => option.code).filter((code) => FORM_TEST_COUNTRIES.includes(code)),
    );
    expect(double.countryOptions().length).toBeLessThan(real.length);
  });

  it("leaves everything else in the module as it is, and the real list whole", () => {
    expect(double.countryName("PL")).toBe("Polska");
    expect(double.COUNTRY_CODES).toBe(actual.COUNTRY_CODES);
    expect(actual.countryOptions()).toHaveLength(actual.COUNTRY_CODES.length);
  });
});
