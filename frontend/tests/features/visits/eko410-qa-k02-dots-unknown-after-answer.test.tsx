import { act, render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  deferred,
  FARM,
  listed,
  ORCHARD,
  periodUrl,
  stubVisitApi,
  visit,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 K-02, QA addition: "no dot while the count is unknown" must hold after an answer has
// already been shown, not only before the first one. The developer's (iii) contrast holds the very
// first strip read back, where no earlier answer exists, so dots carried over from a previous
// answer (EKO-4-10-M12) went unseen. Here the strip has answered, Warsaw midnight moves it to a new
// period, and that new read is held back: until it answers no day may show a dot or a described
// count, and once it answers the dots follow the new answer. Synthetic values only (ADR-0005).
inDeviceZone();

const FIRST_STRIP = periodUrl("2026-11-16", "2026-11-20");
const NEXT_STRIP = periodUrl("2026-11-17", "2026-11-21");

// 17 Nov 00:30 Warsaw; four visits on 18 Nov. Both days sit in the first and in the next strip.
const PAST_MIDNIGHT = visit("2026-11-16T23:30:00Z", "2026-11-17T00:15:00Z", "planned", ORCHARD);
const FOUR = ["08", "09", "10", "11"].map((hour) =>
  visit(`2026-11-18T${hour}:00:00Z`, `2026-11-18T${hour}:30:00Z`, "planned", FARM),
);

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

function days(): HTMLElement[] {
  return within(screen.getByRole("group", { name: "Wybierz dzień" })).getAllByRole("button");
}

function dotCounts(): number[] {
  return days().map((day) => day.querySelectorAll(".day-dot").length);
}

describe("K-02 (QA): no dot while the count is unknown, even after an earlier answer", () => {
  it("after Warsaw midnight, while the new strip read is held back, no day shows a dot; its answer brings them", async () => {
    clockAt("2026-11-16T22:59:00Z");
    const pending = deferred<VisitReply>();
    stubVisitApi({
      [`GET ${FIRST_STRIP}`]: listed(PAST_MIDNIGHT, ...FOUR),
      [`GET ${periodUrl("2026-11-16", "2026-11-16")}`]: listed(),
      [`GET ${NEXT_STRIP}`]: () => pending.promise,
      [`GET ${periodUrl("2026-11-17", "2026-11-17")}`]: listed(PAST_MIDNIGHT),
    });
    window.history.replaceState(null, "", "/moj-dzien");
    render(
      <SessionContext value={{ subject: "synthetic-subject-0410", name: "Anna Testowa", roles: ["rep"] }}>
        <App />
      </SessionContext>,
    );

    // The earlier answer is shown: the precondition that makes a carried-over dot possible.
    await screen.findAllByText(/^\d+ wizyt/);
    expect(dotCounts()).toEqual([0, 1, 4, 0, 0]);

    act(() => {
      vi.advanceTimersByTime(61_000);
    });
    await vi.waitFor(() => {
      expect(days()[0]).toHaveAccessibleName("wtorek, 17 listopada 2026");
    });

    // The count is unknown for every day of the new strip: no description and no dot anywhere,
    // although 17 and 18 Nov had dots a moment ago.
    days().forEach((day) => {
      expect(day).not.toHaveAccessibleDescription();
    });
    expect(dotCounts()).toEqual([0, 0, 0, 0, 0]);

    // Contrast: the same days with the count known again show their dots.
    await act(async () => {
      pending.resolve(listed(PAST_MIDNIGHT, ...FOUR));
      await pending.promise;
    });
    await screen.findAllByText(/^\d+ wizyt/);
    expect(dotCounts()).toEqual([1, 4, 0, 0, 0]);
    expect(days()[0]).toHaveAccessibleDescription("1 wizyta");
  });
});
