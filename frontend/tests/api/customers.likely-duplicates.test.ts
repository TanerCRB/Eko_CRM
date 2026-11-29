// @vitest-environment node
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  createCustomer,
  editCustomer,
  parseCustomer,
  type CustomerInput,
  type CustomerRecord,
  type CustomerSaved,
} from "../../src/api/customers";
import { CUSTOMERS_URL, stubCustomerApi } from "../support/customers-http";

// EKO-3-09 K-07, the contracts layer: `likely_duplicates` is read beside the record, never into
// it, and a part of it the SPA cannot read costs the save nothing. Synthetic values (ADR-0005).
const SAVED_ID = "0b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e";
const MATCHED_ID = "1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f";
const OTHER_MATCHED_ID = "2d3e4f5a-6b7c-4d8e-9f0a-1b2c3d4e5f6a";

const input: CustomerInput = { name: "Gospodarstwo Podobne", country: "PL", contacts: [] };

const record: CustomerRecord = {
  id: SAVED_ID,
  name: "Gospodarstwo Podobne",
  country: "PL",
  street: null,
  postal_code: null,
  town: "Zielonka",
  voivodeship: null,
  county: null,
  tax_id: null,
  contacts: [{ kind: "phone", value: "+48601309101", note: null, primary: true }],
  archived: false,
};

const warned: CustomerSaved = {
  ...record,
  likely_duplicates: [
    { customer_id: MATCHED_ID, matched: ["phone", "name_and_town"] },
    { customer_id: OTHER_MATCHED_ID, matched: ["email"] },
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("K-07 G-7: the current parseCustomer reads a warned body as the same record", () => {
  it("returns the same record for a warned body as for an unwarned one", () => {
    const unwarned = parseCustomer(JSON.parse(JSON.stringify(record)));
    const fromWarned = parseCustomer(JSON.parse(JSON.stringify(warned)));

    expect(unwarned).toEqual(record);
    expect(fromWarned).toEqual(unwarned);
  });
});

const saves = [
  {
    label: "a create",
    route: `POST ${CUSTOMERS_URL}`,
    status: 201 as const,
    save: () => createCustomer(input),
    kind: "created",
  },
  {
    label: "an edit",
    route: `PUT ${CUSTOMERS_URL}/${SAVED_ID}`,
    status: 200 as const,
    save: () => editCustomer(SAVED_ID, input),
    kind: "saved",
  },
];

for (const { label, route, status, save, kind } of saves) {
  describe(`K-07: ${label} answered with likely_duplicates`, () => {
    it("is a success carrying the record and each entry's identifier and rules", async () => {
      stubCustomerApi({ [route]: { status, body: warned } });

      await expect(save()).resolves.toEqual({
        kind,
        customer: record,
        likelyDuplicates: [
          { customer_id: MATCHED_ID, matched: ["phone", "name_and_town"] },
          { customer_id: OTHER_MATCHED_ID, matched: ["email"] },
        ],
      });
    });

    it("contrast: an answer without the field, as an older backend sends, carries no warning", async () => {
      stubCustomerApi({ [route]: { status, body: record } });

      await expect(save()).resolves.toEqual({ kind, customer: record, likelyDuplicates: null });
    });

    const unreadable: [string, string][] = [
      ["null", "null"],
      ["a string", '"phone"'],
      ["an object", `{"customer_id":"${MATCHED_ID}","matched":["phone"]}`],
      ["an empty list", "[]"],
    ];
    for (const [what, field] of unreadable) {
      it(`edge: a field that is ${what} is still the success, with no warning`, async () => {
        const body = JSON.stringify(record).replace(/}$/, `,"likely_duplicates":${field}}`);
        stubCustomerApi({ [route]: { status, raw: body } });

        await expect(save()).resolves.toEqual({ kind, customer: record, likelyDuplicates: null });
      });
    }

    const unreadableEntries: [string, string][] = [
      ["not an object", "7"],
      ["an identifier that is not a UUID", '{"customer_id":"not-a-customer","matched":["phone"]}'],
      [
        "a UUID followed by a path",
        `{"customer_id":"${MATCHED_ID}/archive","matched":["phone"]}`,
      ],
      ["markup as its identifier", '{"customer_id":"<b>x</b>","matched":["phone"]}'],
      ["a number as its identifier", '{"customer_id":7,"matched":["phone"]}'],
      ["rules that are not a list", `{"customer_id":"${MATCHED_ID}","matched":"phone"}`],
    ];
    for (const [what, entry] of unreadableEntries) {
      it(`edge: an entry that is ${what} is left out, the others and the warning stay`, async () => {
        const field = `[${entry},{"customer_id":"${OTHER_MATCHED_ID}","matched":["email"]}]`;
        const body = JSON.stringify(record).replace(/}$/, `,"likely_duplicates":${field}}`);
        stubCustomerApi({ [route]: { status, raw: body } });

        await expect(save()).resolves.toEqual({
          kind,
          customer: record,
          likelyDuplicates: [{ customer_id: OTHER_MATCHED_ID, matched: ["email"] }],
        });
      });
    }

    it("edge: a list whose only entry is unreadable is still a warning, with no entry", async () => {
      const body = JSON.stringify(record).replace(/}$/, ',"likely_duplicates":[{"matched":[]}]}');
      stubCustomerApi({ [route]: { status, raw: body } });

      await expect(save()).resolves.toEqual({ kind, customer: record, likelyDuplicates: [] });
    });

    it("edge: a rule this SPA does not know is left out of the entry", async () => {
      const field = `[{"customer_id":"${MATCHED_ID}","matched":["tax_id","phone",1]}]`;
      const body = JSON.stringify(record).replace(/}$/, `,"likely_duplicates":${field}}`);
      stubCustomerApi({ [route]: { status, raw: body } });

      await expect(save()).resolves.toEqual({
        kind,
        customer: record,
        likelyDuplicates: [{ customer_id: MATCHED_ID, matched: ["phone"] }],
      });
    });

    it("edge: a customer listed twice is one entry", async () => {
      const field =
        `[{"customer_id":"${MATCHED_ID}","matched":["phone"]},` +
        `{"customer_id":"${MATCHED_ID}","matched":["email"]}]`;
      const body = JSON.stringify(record).replace(/}$/, `,"likely_duplicates":${field}}`);
      stubCustomerApi({ [route]: { status, raw: body } });

      await expect(save()).resolves.toEqual({
        kind,
        customer: record,
        likelyDuplicates: [{ customer_id: MATCHED_ID, matched: ["phone"] }],
      });
    });

    it("contrast: a warned body whose record is unreadable is the failure it was before", async () => {
      const body = JSON.stringify({ ...warned, contacts: "none" });
      stubCustomerApi({ [route]: { status, raw: body } });

      await expect(save()).resolves.toEqual({ kind: "failed" });
    });
  });
}
