import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { CustomerRecord } from "../../../src/api/customers";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  actionList,
  CUSTOMER_ID,
  note,
  NOTE_ID,
  noteActionsUrl,
  sequence,
  stubActionApi,
  type ActionReply,
  type RecordedCall,
} from "../../support/actions-http";
import { inDeviceZone } from "../../support/zone";
import { warmCustomerScreens } from "../../support/customers-warm";

// EKO-4-06 Reviewer R-01: an archive the server confirms (200, `archived: true`) has cancelled the
// customer's open actions, so every note action list already shown on the customer screen is read
// again and shows the stored statuses; an archive that failed, or was answered with the opposite
// state, and a restore, which changes no action, send no further read. Device in New York, every
// answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const CUSTOMER_URL = `/api/customers/${CUSTOMER_ID}`;
const ARCHIVE_URL = `${CUSTOMER_URL}/archive`;
const RESTORE_URL = `${CUSTOMER_URL}/restore`;
const NOTES_URL = `${CUSTOMER_URL}/notes`;
const ARCHIVE_TITLE = "Zarchiwizować tego klienta?";
const ARCHIVED_NOTICE = "Klient zarchiwizowany. Możesz go przywrócić.";
const RESTORED_NOTICE =
  "Klient przywrócony. Jest znowu na liście aktywnych klientów. Anulowane wizyty i akcje nie zostały wznowione.";
const ARCHIVE_FAILED = "Nie udało się zarchiwizować klienta. Spróbuj ponownie.";
const LABEL = { to_do: "Do zrobienia", in_progress: "W toku", done: "Wykonane", cancelled: "Anulowane" };

const customer: CustomerRecord = {
  id: CUSTOMER_ID,
  name: "Gospodarstwo Pod Lipą",
  country: "PL",
  contacts: [],
  street: "Polna 7",
  postal_code: "00-950",
  town: "Kłodawa",
  voivodeship: null,
  county: null,
  tax_id: null,
  archived: false,
};
const archivedCustomer: CustomerRecord = { ...customer, archived: true };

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

const toDo = action({ description: "Zadzwonić w sprawie nawozu", status: "to_do" });
const inProgress = action({ description: "Przygotować ofertę na siew", status: "in_progress" });
const open = actionList(toDo, inProgress);
const cancelledByArchive = actionList(
  { ...toDo, status: "cancelled" },
  { ...inProgress, status: "cancelled" },
);

// The customer screen with one note's actions expanded, read once and answered `actionReads`.
async function openWithActions(
  shownCustomer: CustomerRecord,
  write: Record<string, ActionReply>,
  actionReads: () => Promise<ActionReply>,
) {
  const stub = stubActionApi({
    [`GET ${CUSTOMER_URL}`]: { status: 200, body: shownCustomer },
    [`GET ${NOTES_URL}`]: { status: 200, body: { items: [note({ visit_id: null })] } },
    [`GET ${noteActionsUrl(NOTE_ID)}`]: actionReads,
    ...write,
  });
  window.history.replaceState(null, "", `/klienci/${CUSTOMER_ID}`);
  render(
    <SessionContext value={session()}>
      <App />
    </SessionContext>,
  );
  const user = userEvent.setup({ delay: null });
  await screen.findByRole("heading", { level: 1, name: customer.name });
  await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));
  await user.click(await screen.findByRole("button", { name: /^Pokaż zadania z notatki/ }));
  await screen.findByRole("list", { name: "Zadania z notatki" });
  return { ...stub, user };
}

function card(description: string): HTMLElement {
  return screen.getByRole("article", { name: description });
}

function statusOf(description: string): string | null {
  return within(card(description)).queryByText(/.+/, { selector: ".badge" })?.textContent ?? null;
}

function offered(description: string): string[] {
  const group = within(card(description)).queryByRole("group", { name: "Zmień status" });
  return group === null
    ? []
    : within(group)
        .getAllByRole("button")
        .map((button) => button.textContent);
}

function actionReads(calls: readonly RecordedCall[]): number {
  return calls.filter((call) => call.method === "GET" && call.url === noteActionsUrl(NOTE_ID)).length;
}

async function confirmArchive(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Archiwizuj klienta" }));
  const dialog = await screen.findByRole("dialog", { name: ARCHIVE_TITLE });
  await user.click(within(dialog).getByRole("button", { name: "Archiwizuj klienta" }));
}

describe("R-01: a confirmed archive has the expanded note actions read again", () => {
  it("after 200 archived: true the cards show Cancelled and offer only the way back to To do", async () => {
    const { calls, user } = await openWithActions(
      customer,
      { [`POST ${ARCHIVE_URL}`]: { status: 200, body: archivedCustomer } },
      sequence(open, cancelledByArchive),
    );
    expect(statusOf(toDo.description)).toBe(LABEL.to_do);
    expect(statusOf(inProgress.description)).toBe(LABEL.in_progress);

    await confirmArchive(user);

    expect(await screen.findByText(ARCHIVED_NOTICE)).toBeVisible();
    await screen.findAllByText(LABEL.cancelled, { selector: ".badge" });
    expect(statusOf(toDo.description)).toBe(LABEL.cancelled);
    expect(statusOf(inProgress.description)).toBe(LABEL.cancelled);
    expect(offered(toDo.description)).toEqual([LABEL.to_do]);
    expect(offered(inProgress.description)).toEqual([LABEL.to_do]);
    expect(screen.queryByText(LABEL.in_progress, { selector: ".badge" })).toBeNull();
    expect(actionReads(calls)).toBe(2);
  });
});

describe("R-01 contrast: an archive that did not happen, and a restore, send no further read", () => {
  it("an archive answered 500 keeps the list as answered and reads it no more", async () => {
    const { calls, user } = await openWithActions(
      customer,
      { [`POST ${ARCHIVE_URL}`]: { status: 500, body: { detail: "internal error" } } },
      sequence(open, cancelledByArchive),
    );

    await confirmArchive(user);

    expect(await screen.findByText(ARCHIVE_FAILED)).toBeVisible();
    expect(statusOf(toDo.description)).toBe(LABEL.to_do);
    expect(statusOf(inProgress.description)).toBe(LABEL.in_progress);
    expect(actionReads(calls)).toBe(1);
  });

  it("an archive answered 200 with archived: false keeps the list as answered and reads it no more", async () => {
    const { calls, user } = await openWithActions(
      customer,
      { [`POST ${ARCHIVE_URL}`]: { status: 200, body: customer } },
      sequence(open, cancelledByArchive),
    );

    await confirmArchive(user);

    expect(await screen.findByText(ARCHIVE_FAILED)).toBeVisible();
    expect(statusOf(toDo.description)).toBe(LABEL.to_do);
    expect(statusOf(inProgress.description)).toBe(LABEL.in_progress);
    expect(actionReads(calls)).toBe(1);
  });

  it("a confirmed restore changes no action, so the list is not read again", async () => {
    const { calls, user } = await openWithActions(
      archivedCustomer,
      { [`POST ${RESTORE_URL}`]: { status: 200, body: customer } },
      sequence(cancelledByArchive, open),
    );

    await user.click(screen.getByRole("button", { name: "Przywróć klienta" }));

    expect(await screen.findByText(RESTORED_NOTICE)).toBeVisible();
    expect(statusOf(toDo.description)).toBe(LABEL.cancelled);
    expect(statusOf(inProgress.description)).toBe(LABEL.cancelled);
    expect(actionReads(calls)).toBe(1);
  });
});

// QA (EKO-4-06 R-01): the end state above is reached even if the list read before the archive stays
// on screen until the second read answers. Holding that read shows what the rep sees meanwhile: no
// card still claiming To do / In progress and no button offering a change from a status the server
// no longer holds. Contrast: the same held read, once answered, shows the Cancelled cards.
describe("R-01 while the second read is pending: no stale open status stays on screen", () => {
  it("between a confirmed archive and the answer to the second read no card shows To do or In progress", async () => {
    let release: (reply: ActionReply) => void = () => undefined;
    const held = new Promise<ActionReply>((resolve) => {
      release = resolve;
    });
    let served = 0;
    const reads = () => {
      served += 1;
      return served === 1 ? Promise.resolve(open) : held;
    };
    const { calls, user } = await openWithActions(
      customer,
      { [`POST ${ARCHIVE_URL}`]: { status: 200, body: archivedCustomer } },
      reads,
    );
    expect(statusOf(toDo.description)).toBe(LABEL.to_do);

    await confirmArchive(user);

    expect(await screen.findByText(ARCHIVED_NOTICE)).toBeVisible();
    await vi.waitFor(() => {
      expect(actionReads(calls)).toBe(2);
    });
    expect(screen.queryByRole("article", { name: toDo.description })).toBeNull();
    expect(screen.queryByRole("article", { name: inProgress.description })).toBeNull();
    expect(screen.queryByText(LABEL.to_do, { selector: ".badge" })).toBeNull();
    expect(screen.queryByText(LABEL.in_progress, { selector: ".badge" })).toBeNull();
    expect(screen.queryByRole("group", { name: "Zmień status" })).toBeNull();

    release(cancelledByArchive);

    await screen.findAllByText(LABEL.cancelled, { selector: ".badge" });
    expect(statusOf(toDo.description)).toBe(LABEL.cancelled);
    expect(statusOf(inProgress.description)).toBe(LABEL.cancelled);
  });
});
