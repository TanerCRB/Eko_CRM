import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  actionList,
  CUSTOMER_ID,
  note,
  NOTE_ID,
  noteActionsUrl,
  statusUrl,
} from "../../support/actions-http";
import { FARM_RECORD } from "../../support/notes-http";
import {
  readsOf,
  REMINDERS_URL,
  reminders,
  remindersReads,
  replies,
  stubAppApi,
  type AppReplySource,
  type RecordedCall,
} from "../../support/reminders-http";
import { inDeviceZone } from "../../support/zone";
import { warmCustomerScreens } from "../../support/customers-warm";

// QA (EKO-4-05 K-07, "at no other time"): the reminders are read again only after a status change
// or a create the server accepted in this SPA, and at the Warsaw midnight. The EKO-4-06 archive
// re-read (a `revision` bump on the customer screen) reads the note's actions again, and must not
// read the reminders. Contrast: the same screen, the same expanded list, the same due action moved
// to Cancelled by an accepted status change instead of an archive, reads them once more. Device in
// New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const CUSTOMER_URL = `/api/customers/${CUSTOMER_ID}`;
const ARCHIVE_URL = `${CUSTOMER_URL}/archive`;
const NOTES_URL = `${CUSTOMER_URL}/notes`;
const ARCHIVE_TITLE = "Zarchiwizować tego klienta?";
const ARCHIVED_NOTICE = "Klient zarchiwizowany. Możesz go przywrócić.";
const CANCELLED = "Anulowane";

beforeAll(warmCustomerScreens);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function session(): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] };
}

const due = action({ description: "Zaległe A", due_date: "2026-11-20", overdue: true });
const cancelled = { ...due, status: "cancelled" as const };

async function openExpanded(write: Record<string, AppReplySource>) {
  const stub = stubAppApi({
    [`GET ${REMINDERS_URL}`]: replies(reminders(due), reminders()),
    [`GET ${CUSTOMER_URL}`]: { status: 200, body: FARM_RECORD },
    [`GET ${NOTES_URL}`]: { status: 200, body: { items: [note({ visit_id: null })] } },
    [`GET ${noteActionsUrl(NOTE_ID)}`]: replies(actionList(due), actionList(cancelled)),
    ...write,
  });
  window.history.replaceState(null, "", `/klienci/${CUSTOMER_ID}`);
  render(
    <SessionContext value={session()}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  const user = userEvent.setup({ delay: null });
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));
  await user.click(await screen.findByRole("button", { name: /^Pokaż zadania z notatki/ }));
  await screen.findByRole("article", { name: due.description });
  await vi.waitFor(() => {
    expect(remindersReads(stub.calls)).toBe(1);
  });
  return { ...stub, user };
}

function noteReads(calls: readonly RecordedCall[]): number {
  return readsOf(calls, noteActionsUrl(NOTE_ID));
}

// EKO-1-44: read in a 50 ms poll; the card stays mounted while its badge changes, so the
// whole-screen role query runs again only once the card it found is no longer in the document.
let card: { description: string; element: HTMLElement } | undefined;

function badgeOf(description: string): string | null {
  if (card?.description !== description || !card.element.isConnected) {
    card = { description, element: screen.getByRole("article", { name: description }) };
  }
  return within(card.element).queryByText(/.+/, { selector: ".badge" })?.textContent ?? null;
}

// Lets every answer already given reach the screen before a count is taken.
async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
}

describe("K-07 at no other time: the archive's re-read of the note actions reads no reminders", () => {
  it("a confirmed archive (200, archived: true) reads the note's actions again and the reminders not", async () => {
    const { calls, user } = await openExpanded({
      [`POST ${ARCHIVE_URL}`]: { status: 200, body: { ...FARM_RECORD, archived: true } },
    });

    await user.click(screen.getByRole("button", { name: "Archiwizuj klienta" }));
    const dialog = await screen.findByRole("dialog", { name: ARCHIVE_TITLE });
    await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));

    expect(await screen.findByText(ARCHIVED_NOTICE)).toBeVisible();
    await vi.waitFor(() => {
      expect(badgeOf(due.description)).toBe(CANCELLED);
    });
    await settle();
    expect(noteReads(calls)).toBe(2);
    expect(remindersReads(calls)).toBe(1);
  });

  it("contrast: the same action moved to Cancelled by an accepted status change reads them once more", async () => {
    const { calls, user } = await openExpanded({
      [`POST ${statusUrl(due.id)}`]: { status: 200, body: cancelled },
    });

    const card = screen.getByRole("article", { name: due.description });
    await user.click(within(card).getByRole("button", { name: CANCELLED }));

    await vi.waitFor(() => {
      expect(badgeOf(due.description)).toBe(CANCELLED);
    });
    await settle();
    expect(noteReads(calls)).toBe(2);
    expect(remindersReads(calls)).toBe(2);
  });
});
