import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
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

// EKO-4-08 QA, fix round 1 (Reviewer R-03, developer assumption A-02 revised): the refusal text shown
// outside a dialog is cleared by the next answered change in the same list, also when that answer is
// a 422 or a plain failure that keeps the other visit's dialog open. Contrast: the same dialog opened
// and typed in but not yet answered leaves the text in place, so the answer is what clears it.
// My day, device in New York, synthetic values only.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const TODAY = "2026-10-24";
const CANCELLED_TEXT = "Ta wizyta została odwołana i nie można jej już zmienić.";
const NONEXISTENT =
  "Tej godziny nie ma tego dnia: zegary przestawia się wtedy o godzinę do przodu. Wybierz inną godzinę.";
const SAVE_FAILED = "Nie udało się zapisać zmiany. Spróbuj ponownie.";

const FIRST = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const SECOND = visit("2026-10-24T15:00:00Z", "2026-10-24T16:00:00Z", "planned", ORCHARD);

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

function card(): HTMLElement {
  return screen.getByRole("article", { name: "Najbliższa wizyta" });
}

// FIRST's cancel is refused 409 visit cancelled and re-read as Cancelled, so its text stays outside any
// dialog; SECOND is then the next visit, and its move dialog is opened with a typed start.
async function refuseFirstThenTypeOnSecond(secondMove: VisitReply) {
  let current = [FIRST, SECOND];
  const list: ReplySource = () => Promise.resolve(listed(...current));
  clockAt("2026-10-24T12:00:00Z");
  stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: list,
    [`GET ${periodUrl(TODAY, TODAY)}`]: list,
    [`POST ${VISITS_URL}/${FIRST.id}/cancel`]: () => {
      current = [{ ...FIRST, state: "cancelled" }, SECOND];
      return Promise.resolve<VisitReply>({ status: 409, body: { detail: "visit cancelled" } });
    },
    [`PUT ${VISITS_URL}/${SECOND.id}`]: () => Promise.resolve(secondMove),
  });
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", MY_DAY);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  await screen.findByRole("article", { name: "Najbliższa wizyta" });

  await user.click(within(card()).getByRole("button", { name: /^Usuń wizytę/ }));
  const remove = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
  await user.click(within(remove).getByRole("button", { name: "Odwołaj wizytę" }));
  await waitFor(() => {
    expect(within(card()).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
  });
  expect(screen.getByText(CANCELLED_TEXT).closest("dialog")).toBeNull();

  await user.click(within(card()).getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  const startTime = within(dialog).getByLabelText(/^Godzina rozpoczęcia/);
  await user.clear(startTime);
  await user.type(startTime, "16:30");
  return { user, dialog };
}

describe("QA R-03: an answered change of another visit that keeps its dialog open clears the earlier refusal text", () => {
  const kept: [string, VisitReply, string][] = [
    [
      "a 422",
      {
        status: 422,
        body: { detail: [{ type: "nonexistent_local_time", loc: ["body", "start"], msg: "fixed text" }] },
      },
      NONEXISTENT,
    ],
    ["a 500", { status: 500, body: { detail: "storage unavailable" } }, SAVE_FAILED],
  ];

  it.each(kept)("%s on the other visit's move: its dialog stays with its answer, the earlier text is gone", async (_, reply, answerText) => {
    const { user, dialog } = await refuseFirstThenTypeOnSecond(reply);
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    expect(await within(dialog).findByText(answerText)).toBeVisible();

    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("16:30");
    expect(screen.queryByText(CANCELLED_TEXT)).not.toBeInTheDocument();
  });

  it("contrast: the same dialog opened and typed in, not yet answered, leaves the earlier text in place", async () => {
    const { dialog } = await refuseFirstThenTypeOnSecond({ status: 500, body: { detail: "storage unavailable" } });

    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(screen.getByText(CANCELLED_TEXT).closest("dialog")).toBeNull();
  });
});
