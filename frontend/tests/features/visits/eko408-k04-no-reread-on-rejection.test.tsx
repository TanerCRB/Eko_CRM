import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  FARM,
  listed,
  periodUrl,
  stubVisitApi,
  visit,
  VISITS_URL,
  type RecordedCall,
  type ReplySource,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-08 K-04: a 422, a plain failure (500, network error, an unknown 409 detail) and a 403 read
// nothing again and keep the move dialog open with its typed values; contrast: the same dialog
// answered 409 visit held reads the lists again. Device in New York, synthetic values only.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const TODAY = "2026-10-24";
const NONEXISTENT =
  "Tej godziny nie ma tego dnia: zegary przestawia się wtedy o godzinę do przodu. Wybierz inną godzinę.";
const SAVE_FAILED = "Nie udało się zapisać zmiany. Spróbuj ponownie.";
const ACCOUNT_REFUSED = "Twoje konto nie może zmieniać wizyt.";
const NOT_OWN = "Ta wizyta należy do innego handlowca. Zmienić ją może tylko jej opiekun.";
const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";

const PLANNED = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const MOVE_URL = `PUT ${VISITS_URL}/${PLANNED.id}`;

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

async function openMoveAndType(answer: ReplySource, roles: SessionInfo["roles"] = ["rep"]) {
  clockAt("2026-10-24T12:00:00Z");
  const stub = stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: listed(PLANNED),
    [`GET ${periodUrl(TODAY, TODAY)}`]: listed(PLANNED),
    // A rep who also manages asks for its own visits only (EKO-4-14, #276).
    [`GET ${periodUrl(TODAY, "2026-10-28")}&own=true`]: listed(PLANNED),
    [`GET ${periodUrl(TODAY, TODAY)}&own=true`]: listed(PLANNED),
    [MOVE_URL]: answer,
  });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", MY_DAY);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles }}>
      <App />
    </SessionContext>,
  );
  const card = await screen.findByRole("article", { name: "Najbliższa wizyta" });
  await user.click(within(card).getByRole("button", { name: /^Zmień termin/ }));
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

// Lets every effect the rendered answer scheduled run, so a re-read it started would be recorded.
async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

function readsAfterChange(calls: readonly RecordedCall[]): string[] {
  const at = calls.findIndex((call) => call.method !== "GET");
  return calls.slice(at + 1).filter((call) => call.method === "GET").map((call) => call.url);
}

function expectTypedValuesKept(dialog: HTMLElement) {
  expect(dialog).toBeVisible();
  expect(within(dialog).getByLabelText(/^Data rozpoczęcia/)).toHaveValue("2026-03-29");
  expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("02:30");
}

describe("K-04: a 422 reads nothing again and keeps the dialog, its typed values and field errors", () => {
  it("422 nonexistent start: the error is at the field, the values are kept, no list is read", async () => {
    const { calls, dialog } = await openMoveAndType({
      status: 422,
      body: { detail: [{ type: "nonexistent_local_time", loc: ["body", "start"], msg: "fixed text" }] },
    });
    expect(await within(dialog).findByText(NONEXISTENT)).toBeVisible();
    await settle();

    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveAccessibleDescription(NONEXISTENT);
    expectTypedValuesKept(dialog);
    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(readsAfterChange(calls)).toEqual([]);
  });

  it("contrast: the same dialog and typed values answered 409 visit held read the lists again", async () => {
    const { calls, dialog } = await openMoveAndType({ status: 409, body: { detail: "visit held" } });
    await screen.findAllByText(HELD_TEXT);
    await settle();

    expect(readsAfterChange(calls).length).toBeGreaterThan(0);
    expectTypedValuesKept(dialog);
  });
});

describe("K-04 edges: a plain failure or a 403 reads nothing again and keeps the dialog", () => {
  const plainFailures: [string, ReplySource][] = [
    ["a 500", { status: 500, body: { detail: "storage unavailable" } }],
    ["a network error", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["an unknown 409 detail", { status: 409, body: { detail: "something else" } }],
  ];

  it.each(plainFailures)("%s shows the failure text, keeps the typed values and reads nothing", async (_, answer) => {
    const { calls, dialog } = await openMoveAndType(answer);
    expect(await within(dialog).findByText(SAVE_FAILED)).toBeVisible();
    await settle();

    expectTypedValuesKept(dialog);
    expect(readsAfterChange(calls)).toEqual([]);
  });

  it("a rep-only 403 shows the account message and reads nothing", async () => {
    const { calls, dialog } = await openMoveAndType({ status: 403, body: { detail: "not permitted" } });
    expect(await within(dialog).findByText(ACCOUNT_REFUSED)).toBeVisible();
    await settle();

    expectTypedValuesKept(dialog);
    expect(readsAfterChange(calls)).toEqual([]);
  });

  it("a rep+manager 403 shows the not-own message and reads nothing", async () => {
    const { calls, dialog } = await openMoveAndType(
      { status: 403, body: { detail: "not permitted" } },
      ["rep", "manager"],
    );
    expect(await within(dialog).findByText(NOT_OWN)).toBeVisible();
    await settle();

    expectTypedValuesKept(dialog);
    expect(readsAfterChange(calls)).toEqual([]);
  });
});
