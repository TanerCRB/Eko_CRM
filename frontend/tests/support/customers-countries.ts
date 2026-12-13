import type * as Countries from "../../src/api/countries";

// EKO-1-44: the customer form re-creates every option of its country select on each keystroke, and
// in development mode each option costs a stack capture; the real list's 249 options were about
// half of a form test's CPU time. The form tests render this short list instead. It keeps the
// codes the tests select (PL, DE) and one more, in the real list's order and shape; the real list
// itself is covered by api/countries.test.ts. Use it from a test file with:
//   vi.mock("../../../src/api/countries", async (importOriginal) =>
//     (await import("../../support/customers-countries")).withFormTestCountries(await importOriginal()));
export const FORM_TEST_COUNTRIES: readonly string[] = ["CZ", "DE", "PL"];

export function withFormTestCountries(actual: typeof Countries): typeof Countries {
  return {
    ...actual,
    countryOptions: () =>
      actual.countryOptions().filter((option) => FORM_TEST_COUNTRIES.includes(option.code)),
  };
}
