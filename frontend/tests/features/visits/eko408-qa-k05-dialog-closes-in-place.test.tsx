import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  deferred,
  FARM,
  listed,
  ORCHARD,
  periodUrl,
  stubVisitApi,
  visit,
  VISITS_URL,
  type ReplySource,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-08 QA, K-05 (G-2 A): the refused dialog closes because the re-read visit no longer offers
// the action, not because its row was mounted again. In My day the K-05 tests refuse the next-visit
// card, which a Held re-read moves into the agenda: that remount drops the dialog on its own, so
// "the dialog never closed by the re-read" passed them. Here the refused visit is an agenda row
// (another visit is the next one) or a week row, which stays the same node through the re-read.
// Device in New York, synthetic values only.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const SCHEDULE = "/wizyty";
const TODAY = "2026-10-24";
const STRIP = periodUrl(TODAY, "2026-10-28");
const DAY = periodUrl(TODAY, TODAY);
const WEEK = periodUrl("2026-10-19", "2026-10-25");
const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";
const RESTORE_TEXT = "Klient tej wizyty jest zarchiwizowany. Przywróć go, aby zmienić termin wizyty.";

// The next visit in My day; the refused one comes after it, so it is listed in the agenda.
const NEXT = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const REFUSED = visit("2026-10-24T15:00:00Z", "2026-10-24T16:00:00Z", "planned", ORCHARD);
const AS_HELD: Visit = { ...REFUSED, state: "held" };
const MOVE_URL = `PUT ${VISITS_URL}/${REFUSED.id}`;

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

// The list routes answer [NEXT, REFUSED] until the move has been answered; after it, every read
// waits for the test to release `reread`.
async function openAndMove(path: string, listUrls: readonly string[], refusal: VisitReply) {
  let answered = false;
  const reread = deferred<VisitReply>();
  const routes: Record<string, ReplySource> = {
    [MOVE_URL]: () => {
      answered = true;
      return Promise.resolve(refusal);
    },
  };
  for (const url of listUrls) {
    routes[`GET ${url}`] = () => (answered ? reread.promise : Promise.resolve(listed(NEXT, REFUSED)));
  }
  clockAt("2026-10-24T12:00:00Z");
  stubVisitApi(routes);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  await screen.findByText(ORCHARD.name);
  const row = itemOf(ORCHARD.name);
  await user.click(within(row).getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
  const release = async (reply: VisitReply) => {
    reread.resolve(reply);
    await act(async () => {
      await reread.promise;
    });
  };
  return { row, dialog, release };
}

function itemOf(name: string): HTMLElement {
  const found = screen
    .getAllByRole("listitem")
    .find((item) => within(item).queryByRole("heading", { name }) !== null);
  if (found === undefined) {
    throw new Error(`no listed visit for ${name}`);
  }
  return found;
}

describe("QA K-05: the refused dialog closes in place when the re-read visit no longer offers its action", () => {
  it("My day agenda row, 409 visit held re-read as Held: the row stays, the dialog closes, the text is outside it", async () => {
    const { row, release } = await openAndMove(MY_DAY, [STRIP, DAY], {
      status: 409,
      body: { detail: "visit held" },
    });
    await screen.findAllByText(HELD_TEXT);
    await release(listed(NEXT, AS_HELD));

    // The same row node: nothing was mounted again, so only the re-read state can close the dialog.
    expect(itemOf(ORCHARD.name)).toBe(row);
    expect(within(row).getByText("Odbyta")).toBeVisible();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const text = screen.getByText(HELD_TEXT);
    expect(text).toBeVisible();
    expect(text.closest("dialog")).toBeNull();
  });

  it("contrast: the same agenda row, 409 restore it first re-read as Planned: the dialog stays with the text inside it", async () => {
    const { row, dialog, release } = await openAndMove(MY_DAY, [STRIP, DAY], {
      status: 409,
      body: { detail: "restore it first" },
    });
    await within(dialog).findByText(RESTORE_TEXT);
    await release(listed(NEXT, REFUSED));

    expect(itemOf(ORCHARD.name)).toBe(row);
    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(within(dialog).getByText(RESTORE_TEXT)).toBeVisible();
    expect(screen.getAllByText(RESTORE_TEXT)).toHaveLength(1);
  });

  it("Visits, week layout, 409 visit held re-read as Held: the row stays, the dialog closes, the text is outside it", async () => {
    const { row, release } = await openAndMove(SCHEDULE, [WEEK], {
      status: 409,
      body: { detail: "visit held" },
    });
    await screen.findAllByText(HELD_TEXT);
    await release(listed(NEXT, AS_HELD));

    expect(itemOf(ORCHARD.name)).toBe(row);
    expect(within(row).getByText("Odbyta")).toBeVisible();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const text = screen.getByText(HELD_TEXT);
    expect(text).toBeVisible();
    expect(text.closest("dialog")).toBeNull();
  });
});
