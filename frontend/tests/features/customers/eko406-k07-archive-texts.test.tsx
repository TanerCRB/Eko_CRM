import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { CustomerRecord } from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import {
  ARCHIVE_URL,
  RESTORE_URL,
  openCustomer,
  requests,
  stored,
  storedWith,
} from "../../support/customers-edit";
import { warmCustomerScreens } from "../../support/customers-warm";

// EKO-4-06 K-07: the archive confirmation and the restore notice state the effects that are true
// on the server now, and make no claim about Google (removal from Google is EKO-5-02).

const ARCHIVE_TITLE = "Zarchiwizować tego klienta?";
const NEW_CONSEQUENCE =
  "Klient zniknie z listy aktywnych klientów. Jego zaplanowane wizyty i otwarte akcje zostaną anulowane. Wcześniejsze wizyty, notatki i zakończone akcje pozostaną zapisane. Możesz później przywrócić klienta, ale przywrócenie nie wznowi anulowanych wizyt ani akcji.";
const OLD_CONSEQUENCE =
  "Klient zniknie z listy aktywnych klientów. Jego dane pozostaną zapisane i możesz go później przywrócić.";
const NEW_RESTORED =
  "Klient przywrócony. Jest znowu na liście aktywnych klientów. Anulowane wizyty i akcje nie zostały wznowione.";
const OLD_RESTORED = "Klient przywrócony. Jest znowu na liście aktywnych klientów.";
const RESTORE_FAILED = "Nie udało się przywrócić klienta. Spróbuj ponownie.";

const archived = storedWith({ archived: true });
const restoredAnswer: CustomerRecord = storedWith({ archived: false });
const unchangedAnswer: CustomerRecord = storedWith({ archived: true });

beforeAll(warmCustomerScreens);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("K-07 the archive confirmation states the true effects", () => {
  it("renders the new consequence text, not the EKO-3-05 one, and sends nothing before confirming", async () => {
    const user = userEvent.setup({ delay: null });
    const { calls } = await openCustomer(stored);

    await user.click(screen.getByRole("button", { name: "Archiwizuj klienta" }));

    const dialog = await screen.findByRole("dialog", { name: ARCHIVE_TITLE });
    expect(dialog).toHaveAccessibleDescription(NEW_CONSEQUENCE);
    expect(dialog).not.toHaveAccessibleDescription(OLD_CONSEQUENCE);
    expect(requests(calls, "POST", ARCHIVE_URL)).toHaveLength(0);
  });

  it("makes no claim about Google or the calendar", async () => {
    const user = userEvent.setup({ delay: null });
    await openCustomer(stored);

    await user.click(screen.getByRole("button", { name: "Archiwizuj klienta" }));

    const dialog = await screen.findByRole("dialog", { name: ARCHIVE_TITLE });
    expect(dialog.textContent).not.toMatch(/google|kalendarz/i);
  });
});

describe("K-07 the restore notice states that nothing is resumed", () => {
  it("shows the new notice after a 200 answer archived: false, with no Google claim", async () => {
    const user = userEvent.setup({ delay: null });
    await openCustomer(archived, { [`POST ${RESTORE_URL}`]: { status: 200, body: restoredAnswer } });

    await user.click(screen.getByRole("button", { name: "Przywróć klienta" }));

    const notice = await screen.findByRole("status");
    expect(notice).toHaveTextContent(NEW_RESTORED);
    expect(notice.textContent).not.toBe(OLD_RESTORED);
    expect(notice.textContent).not.toMatch(/google|kalendarz/i);
  });

  it("contrast: a 200 answer with the opposite state shows the failure text, not the notice", async () => {
    const user = userEvent.setup({ delay: null });
    await openCustomer(archived, { [`POST ${RESTORE_URL}`]: { status: 200, body: unchangedAnswer } });

    await user.click(screen.getByRole("button", { name: "Przywróć klienta" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(RESTORE_FAILED);
    expect(screen.queryByText(NEW_RESTORED)).not.toBeInTheDocument();
  });
});
