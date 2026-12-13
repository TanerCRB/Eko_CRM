import { cleanup, render } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { REASSIGN_MAX_CUSTOMERS, type CustomerSummary } from "../../../src/api/customers";
import { ReassignCustomers } from "../../../src/features/customers/ReassignCustomers";
import { messages } from "../../../src/i18n/pl";

// EKO-1-44 (QA): eko307's "500 selected" test now looks for the selection count and the limit
// message only in the element that carries each (`.toolbar span`, `small`), to save the cost of a
// whole-document text query over 501 rows. Its whole-document getByText used to fail as well when
// the same text was shown twice; the narrowed query no longer does (QA mutation EKO-1-44-M51: a
// second copy of the limit message in a <p> passes it). This file keeps that check without the 501
// rows: the toolbar alone, with its text counted in the whole document.

afterEach(() => {
  cleanup();
});

function selected(count: number): CustomerSummary[] {
  return Array.from({ length: count }, (_, index) => ({
    id: `00000000-0000-4000-8000-${String(index).padStart(12, "0")}`,
    name: `Klient ${String(index + 1)}`,
    country: "PL",
    archived: false,
  }));
}

function shown(text: string): number {
  return document.body.textContent.split(text).length - 1;
}

function renderToolbar(count: number) {
  render(createElement(ReassignCustomers, { selected: selected(count), options: [], onReassigned: () => undefined }));
}

describe("EKO-1-44 (QA): the reassign toolbar shows its count and its limit message once", () => {
  it("one over the limit: the count and the limit message each appear exactly once in the document", () => {
    renderToolbar(REASSIGN_MAX_CUSTOMERS + 1);

    expect(shown(messages.customer.selectedCount(REASSIGN_MAX_CUSTOMERS + 1))).toBe(1);
    expect(shown(messages.customer.reassignTooMany)).toBe(1);
  });

  it("contrast: at the limit the same toolbar shows the count once and the limit message not at all", () => {
    renderToolbar(REASSIGN_MAX_CUSTOMERS);

    expect(shown(messages.customer.selectedCount(REASSIGN_MAX_CUSTOMERS))).toBe(1);
    expect(shown(messages.customer.reassignTooMany)).toBe(0);
  });
});
