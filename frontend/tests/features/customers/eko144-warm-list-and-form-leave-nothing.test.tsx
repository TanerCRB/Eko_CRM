import { beforeAll, describe, expect, it } from "vitest";
import { warmCustomerForm, warmSheetList } from "../../support/customers-warm";

// EKO-1-44: the list and form warm-ups run in beforeAll, before the tests of the files that use
// them. Each says it leaves no mount, stub, address or history entry behind; the files' own tests
// compare history only against their own start, so this file states the claim directly, as
// eko144-qa-warm-sheet-leaves-nothing.test.tsx does for the sheet warm-up.

// The first calls are the cold ones (lazy screen import, first renders); the tests measure warm calls.
beforeAll(warmSheetList);
beforeAll(warmCustomerForm);

async function expectNothingLeft(warm: () => Promise<void>) {
  window.history.replaceState(null, "", "/");
  const entries = window.history.length;
  const fetchBefore = globalThis.fetch;

  await warm();

  expect(window.history.length).toBe(entries);
  expect(window.location.pathname).toBe("/");
  expect(document.body.innerHTML).toBe("");
  expect(globalThis.fetch).toBe(fetchBefore);
}

describe("EKO-1-44: the list and form warm-ups leave nothing behind", () => {
  it("the manager's list warm-up adds no history entry and leaves the address, the document and fetch as it found them", async () => {
    await expectNothingLeft(warmSheetList);
  });

  it("the edit form warm-up adds no history entry and leaves the address, the document and fetch as it found them", async () => {
    await expectNothingLeft(warmCustomerForm);
  });
});
