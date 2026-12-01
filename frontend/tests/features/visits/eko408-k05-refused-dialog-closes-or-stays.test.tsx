import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  deferred,
  FARM,
  listed,
  periodUrl,
  stubVisitApi,
  visit,
  VISITS_URL,
  type ReplySource,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-08 K-05 (G-2 A): after a refused change and the re-read, the open dialog closes when the
// visit no longer offers that action, with the refusal text kept outside it; it stays open, with
// the typed values and the text inside it, when the action is still offered. My day, device in
// New York, synthetic values only.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const TODAY = "2026-10-24";
const TOMORROW = "2026-10-25";
const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";
const CANCELLED_TEXT = "Ta wizyta została odwołana i nie można jej już zmienić.";
const RESTORE_TEXT = "Klient tej wizyty jest zarchiwizowany. Przywróć go, aby zmienić termin wizyty.";

const PLANNED = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const MOVE_URL = `PUT ${VISITS_URL}/${PLANNED.id}`;
const CANCEL_URL = `POST ${VISITS_URL}/${PLANNED.id}/cancel`;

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

async function openMyDay(changeRoute: string, refusal: VisitReply) {
  let answered = false;
  const reread = deferred<VisitReply>();
  const list: ReplySource = () => (answered ? reread.promise : Promise.resolve(listed(PLANNED)));
  clockAt("2026-10-24T12:00:00Z");
  stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: list,
    [`GET ${periodUrl(TODAY, TODAY)}`]: list,
    [`GET ${periodUrl(TOMORROW, TOMORROW)}`]: listed(),
    [changeRoute]: () => {
      answered = true;
      return Promise.resolve(refusal);
    },
  });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", MY_DAY);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  const card = await screen.findByRole("article", { name: "Najbliższa wizyta" });
  const release = async (reply: VisitReply) => {
    reread.resolve(reply);
    await act(async () => {
      await reread.promise;
    });
  };
  return { card, user, release };
}

async function moveWithTypedStart(changeRoute: string, refusal: VisitReply) {
  const opened = await openMyDay(changeRoute, refusal);
  await opened.user.click(within(opened.card).getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  const startTime = within(dialog).getByLabelText(/^Godzina rozpoczęcia/);
  await opened.user.clear(startTime);
  await opened.user.type(startTime, "16:30");
  await opened.user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
  return { ...opened, dialog };
}

describe("K-05: the refused dialog closes when the re-read visit no longer offers its action", () => {
  it("a move answered 409 visit held, re-read as Held: no dialog is open, the text is outside it", async () => {
    const { release } = await moveWithTypedStart(MOVE_URL, { status: 409, body: { detail: "visit held" } });
    await screen.findAllByText(HELD_TEXT);
    await release(listed({ ...PLANNED, state: "held" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const text = screen.getByText(HELD_TEXT);
    expect(text).toBeVisible();
    expect(text.closest("dialog")).toBeNull();
  });

  it("contrast: a move answered 409 restore it first, re-read as Planned: the dialog stays with the typed values and the text inside it", async () => {
    const { dialog, release } = await moveWithTypedStart(MOVE_URL, {
      status: 409,
      body: { detail: "restore it first" },
    });
    await within(dialog).findByText(RESTORE_TEXT);
    await release(listed(PLANNED));

    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(dialog).toBeVisible();
    expect(within(dialog).getByText(RESTORE_TEXT)).toBeVisible();
    expect(screen.getAllByText(RESTORE_TEXT)).toHaveLength(1);
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("16:30");
  });
});

describe("K-05 edges", () => {
  it("a cancel re-read as Cancelled: the delete dialog closes and the visit offers nothing", async () => {
    const { card, user, release } = await openMyDay(CANCEL_URL, {
      status: 409,
      body: { detail: "visit cancelled" },
    });
    await user.click(within(card).getByRole("button", { name: /^Usuń wizytę/ }));
    const dialog = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
    await screen.findAllByText(CANCELLED_TEXT);
    await release(listed({ ...PLANNED, state: "cancelled" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const agenda = screen.getByRole("list", { name: "Agenda dnia" });
    expect(within(agenda).getByText("Odwołana")).toBeVisible();
    expect(within(agenda).queryAllByRole("button")).toEqual([]);
    expect(screen.getByText(CANCELLED_TEXT)).toBeVisible();
  });

  it("the still-open dialog closed by the user takes the refusal text with it", async () => {
    const { dialog, user, release } = await moveWithTypedStart(MOVE_URL, {
      status: 409,
      body: { detail: "restore it first" },
    });
    await within(dialog).findByText(RESTORE_TEXT);
    await release(listed(PLANNED));
    await user.click(within(dialog).getByRole("button", { name: "Zamknij" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByText(RESTORE_TEXT)).not.toBeInTheDocument();
  });
});

describe("A-02: the refusal shown outside the dialog belongs to the day it was made on", () => {
  it("choosing another day in My day drops the refusal text", async () => {
    const { user, release } = await moveWithTypedStart(MOVE_URL, { status: 409, body: { detail: "visit held" } });
    await screen.findAllByText(HELD_TEXT);
    await release(listed({ ...PLANNED, state: "held" }));
    expect(screen.getByText(HELD_TEXT)).toBeVisible();

    await user.click(screen.getByRole("button", { name: "niedziela, 25 października 2026" }));
    await screen.findByRole("heading", { name: "Czas na rozmowę" });

    expect(screen.queryByText(HELD_TEXT)).not.toBeInTheDocument();
  });
});
