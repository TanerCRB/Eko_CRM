import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  FARM_RECORD,
  noteList,
  sequence,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
  type ReplySource,
} from "../../support/notes-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-03 integrated with EKO-4-08: a change answered on the visit view follows the same model as
// the lists. A 409 "visit held" reads the visit again and, once it no longer offers the change,
// closes the dialog and shows the refusal on the view; a 422 reads nothing and keeps the dialog
// with its typed values. Device in New York, synthetic values only.
inDeviceZone();

const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";
const NONEXISTENT =
  "Tej godziny nie ma tego dnia: zegary przestawia się wtedy o godzinę do przodu. Wybierz inną godzinę.";
const VISIT_URL = `/api/visits/${VISIT_ID}`;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

async function moveOnVisitView(answer: ReplySource) {
  clockAt("2026-11-20T08:00:00Z");
  const reads: NoteReply[] = [
    { status: 200, body: visitOn("planned") },
    { status: 200, body: visitOn("held") },
  ];
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: sequence(...reads),
    [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList(),
    [`PUT ${VISIT_URL}`]: answer,
  });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", `/wizyty/${VISIT_ID}`);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  await user.click(screen.getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  const startDate = within(dialog).getByLabelText(/^Data rozpoczęcia/);
  const startTime = within(dialog).getByLabelText(/^Godzina rozpoczęcia/);
  await user.clear(startDate);
  await user.type(startDate, "2026-03-29");
  await user.clear(startTime);
  await user.type(startTime, "02:30");
  await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
  return { ...stub, dialog };
}

async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

function visitReadsAfterChange(calls: readonly { method: string; url: string }[]): number {
  const at = calls.findIndex((call) => call.method !== "GET");
  return calls.slice(at + 1).filter((call) => call.method === "GET" && call.url === VISIT_URL).length;
}

describe("EKO-4-03 x EKO-4-08: a change answered on the visit view", () => {
  it("409 visit held re-reads the visit, closes the dialog and shows the refusal on the view", async () => {
    const { calls } = await moveOnVisitView({ status: 409, body: { detail: "visit held" } });

    // The refusal first shows inside the dialog; the re-read then closes it and the view shows it.
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Zmień termin wizyty" })).toBeNull();
    });
    expect(screen.getByText(HELD_TEXT, { selector: "[role=alert]" })).toBeVisible();
    expect(visitReadsAfterChange(calls)).toBe(1);
    // The re-read visit is Held: it offers only "did not happen".
    expect(screen.queryByRole("button", { name: /^Zmień termin/ })).toBeNull();
    expect(screen.getByRole("button", { name: /^Wizyta nie odbyła się/ })).toBeVisible();
  });

  it("contrast: a 422 reads nothing again and keeps the dialog with its typed values", async () => {
    const { calls, dialog } = await moveOnVisitView({
      status: 422,
      body: { detail: [{ type: "nonexistent_local_time", loc: ["body", "start"], msg: "fixed text" }] },
    });
    expect(await within(dialog).findByText(NONEXISTENT)).toBeVisible();
    await settle();

    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(within(dialog).getByLabelText(/^Data rozpoczęcia/)).toHaveValue("2026-03-29");
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("02:30");
    expect(visitReadsAfterChange(calls)).toBe(0);
  });
});
