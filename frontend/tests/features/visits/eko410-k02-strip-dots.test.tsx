import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { declared, rulesFor } from "../../support/cssom";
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

// EKO-4-10 K-02: each strip day shows min(non-cancelled count, 4) dots (G-2 A), none for zero and
// none while the count is unknown; the dots are hidden from assistive technology, and the button's
// name and its described count text are unchanged (EKO-4-01). Days come from warsaw.ts with the
// device in New York. Synthetic values only (ADR-0005).
inDeviceZone();

const STRIP = periodUrl("2026-11-16", "2026-11-20");
const TODAY_READ = periodUrl("2026-11-16", "2026-11-16");
const NAMES = [
  "poniedziałek, 16 listopada 2026",
  "wtorek, 17 listopada 2026",
  "środa, 18 listopada 2026",
  "czwartek, 19 listopada 2026",
  "piątek, 20 listopada 2026",
];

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

function at(day: string, hourUtc: string, state: Visit["state"], moved = false): Visit {
  return visit(`2026-11-${day}T${hourUtc}:00:00Z`, `2026-11-${day}T${hourUtc}:30:00Z`, state, FARM, null, moved);
}

// 17 Nov 00:30 Warsaw is 16 Nov in UTC and in New York: counted on its Warsaw day only.
const PAST_MIDNIGHT = visit("2026-11-16T23:30:00Z", "2026-11-17T00:15:00Z", "planned", ORCHARD);
const FOUR = [at("18", "08", "held"), at("18", "09", "planned", true), at("18", "10", "planned"), at("18", "11", "planned")];
const FIVE = ["07", "08", "09", "10", "11"].map((hour) => at("19", hour, "planned"));
const KEPT = at("20", "09", "planned");
const DROPPED = at("20", "10", "cancelled");

function openMyDay(routes: Record<string, ReplySource>, roles: SessionInfo["roles"] = ["rep"]) {
  const stub = stubVisitApi({ [`GET ${TODAY_READ}`]: listed(), ...routes });
  window.history.replaceState(null, "", "/moj-dzien");
  render(
    <SessionContext value={{ subject: "synthetic-subject-0410", name: "Anna Testowa", roles }}>
      <App />
    </SessionContext>,
  );
  return stub;
}

function days(): HTMLElement[] {
  const strip = screen.getByRole("group", { name: "Wybierz dzień" });
  return within(strip).getAllByRole("button");
}

function dotsOf(day: HTMLElement): Element[] {
  return Array.from(day.querySelectorAll(".day-dot"));
}

function dotCounts(): number[] {
  return days().map((day) => dotsOf(day).length);
}

function describedText(day: HTMLElement): string {
  const id = day.getAttribute("aria-describedby");
  return id === null ? "" : (document.getElementById(id)?.textContent ?? "");
}

async function settledCounts(): Promise<void> {
  await screen.findAllByText(/^\d+ wizyt/);
}

describe("K-02: the dots are min(count, 4), hidden, and the name and description unchanged", () => {
  it("days holding 0, 1, 4, 5 and 1 Planned + 1 Cancelled visits show 0, 1, 4, 4 and 1 dots", async () => {
    clockAt("2026-11-16T10:00:00Z");
    openMyDay({ [`GET ${STRIP}`]: listed(PAST_MIDNIGHT, ...FOUR, ...FIVE, KEPT, DROPPED) });
    await settledCounts();

    expect(dotCounts()).toEqual([0, 1, 4, 4, 1]);
    days().forEach((day, index) => {
      expect(day).toHaveAccessibleName(NAMES[index] ?? "");
    });
    expect(days().map((day) => day.getAttribute("aria-label"))).toEqual(NAMES);
    expect(days()[0]).toHaveAccessibleDescription("0 wizyt");
    expect(days()[1]).toHaveAccessibleDescription("1 wizyta");
    expect(days()[2]).toHaveAccessibleDescription("4 wizyty");
    expect(days()[3]).toHaveAccessibleDescription("5 wizyt");
    expect(days()[4]).toHaveAccessibleDescription("1 wizyta");
    expect(screen.getByText("0 wizyt")).toBeVisible();
  });

  it("every dot sits inside an aria-hidden ancestor within its button", async () => {
    clockAt("2026-11-16T10:00:00Z");
    openMyDay({ [`GET ${STRIP}`]: listed(PAST_MIDNIGHT, ...FOUR, ...FIVE, KEPT, DROPPED) });
    await settledCounts();

    const dots = days().flatMap(dotsOf);
    expect(dots).toHaveLength(10);
    for (const day of days()) {
      for (const dot of dotsOf(day)) {
        const hidden = dot.closest("[aria-hidden='true']");
        expect(hidden).not.toBeNull();
        expect(day.contains(hidden)).toBe(true);
      }
    }
  });

  it("invariant: dots = min(number in the description, 4) on every button", async () => {
    clockAt("2026-11-16T10:00:00Z");
    openMyDay({ [`GET ${STRIP}`]: listed(PAST_MIDNIGHT, ...FOUR, ...FIVE, KEPT, DROPPED) });
    await settledCounts();

    for (const day of days()) {
      const number = /^(\d+) /.exec(describedText(day))?.[1];
      expect(dotsOf(day)).toHaveLength(Math.min(number === undefined ? 0 : Number(number), 4));
    }
  });

  it("invariant holds while the count is unknown: no description, no dot", async () => {
    clockAt("2026-11-16T10:00:00Z");
    openMyDay({ [`GET ${STRIP}`]: () => new Promise<VisitReply>(() => undefined) });
    await screen.findByRole("heading", { level: 1, name: "Mój dzień" });

    for (const day of days()) {
      expect(describedText(day)).toBe("");
      expect(dotsOf(day)).toHaveLength(0);
    }
  });

  it("the limit: thirty visits on one day still show four dots", async () => {
    clockAt("2026-11-16T10:00:00Z");
    const thirty = Array.from({ length: 30 }, (_, index) => {
      const minute = String(index).padStart(2, "0");
      return visit(`2026-11-17T09:${minute}:00Z`, `2026-11-17T09:${minute}:30Z`, "planned");
    });
    openMyDay({ [`GET ${STRIP}`]: listed(...thirty) });
    await settledCounts();

    expect(days()[1]).toHaveAccessibleDescription("30 wizyt");
    expect(dotCounts()).toEqual([0, 4, 0, 0, 0]);
  });
});

describe("K-02: contrasts", () => {
  it("(ii) the same day with its Cancelled visit answered as Planned shows two dots", async () => {
    clockAt("2026-11-16T10:00:00Z");
    openMyDay({ [`GET ${STRIP}`]: listed(KEPT, { ...DROPPED, state: "planned" }) });
    await settledCounts();

    expect(dotCounts()).toEqual([0, 0, 0, 0, 2]);
  });

  it("(iii) while the strip read is held back no day has a dot; once it answers the dots appear", async () => {
    clockAt("2026-11-16T10:00:00Z");
    const pending = deferred<VisitReply>();
    openMyDay({ [`GET ${STRIP}`]: () => pending.promise });
    await screen.findByRole("heading", { level: 1, name: "Mój dzień" });

    expect(dotCounts()).toEqual([0, 0, 0, 0, 0]);
    days().forEach((day) => {
      expect(day).not.toHaveAccessibleDescription();
    });

    await act(async () => {
      pending.resolve(listed(...FOUR));
      await pending.promise;
    });
    await settledCounts();
    expect(dotCounts()).toEqual([0, 0, 4, 0, 0]);
  });

  it("(iii) a failed strip read shows no dot and the counts error", async () => {
    clockAt("2026-11-16T10:00:00Z");
    openMyDay({ [`GET ${STRIP}`]: { status: 503, body: { detail: "x" } } });

    expect(await screen.findByText("Nie udało się wczytać liczby wizyt w tych dniach.")).toBeVisible();
    expect(dotCounts()).toEqual([0, 0, 0, 0, 0]);
  });

  it("(iv) after the next visit's cancel is accepted and the strip re-reads, its day loses one dot", async () => {
    clockAt("2026-11-16T07:00:00Z");
    const next = at("16", "09", "planned");
    const other = at("16", "11", "planned");
    let cancelled = false;
    const answer = () =>
      Promise.resolve(listed(cancelled ? { ...next, state: "cancelled" } : next, other));
    openMyDay({
      [`GET ${STRIP}`]: answer,
      [`GET ${TODAY_READ}`]: answer,
      [`POST ${VISITS_URL}/${next.id}/cancel`]: () => {
        cancelled = true;
        return Promise.resolve<VisitReply>({ status: 200, body: { ...next, state: "cancelled" } });
      },
    });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    const card = await screen.findByRole("article", { name: "Najbliższa wizyta" });
    await settledCounts();
    expect(dotCounts()).toEqual([2, 0, 0, 0, 0]);

    await user.click(within(card).getByRole("button", { name: /^Usuń wizytę/ }));
    const dialog = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));

    await screen.findByText("1 wizyta");
    expect(dotCounts()).toEqual([1, 0, 0, 0, 0]);
  });
});

describe("K-02: calendar edges", () => {
  it("after Warsaw midnight the strip moves and the dots move with their days", async () => {
    clockAt("2026-11-16T22:59:00Z");
    const next = periodUrl("2026-11-17", "2026-11-21");
    openMyDay({
      [`GET ${STRIP}`]: listed(PAST_MIDNIGHT, ...FOUR),
      [`GET ${next}`]: listed(PAST_MIDNIGHT, ...FOUR),
      [`GET ${periodUrl("2026-11-17", "2026-11-17")}`]: listed(PAST_MIDNIGHT),
    });
    await settledCounts();
    expect(dotCounts()).toEqual([0, 1, 4, 0, 0]);

    act(() => {
      vi.advanceTimersByTime(61_000);
    });

    await vi.waitFor(() => {
      expect(days()[0]).toHaveAccessibleName("wtorek, 17 listopada 2026");
    });
    await vi.waitFor(() => {
      expect(dotCounts()).toEqual([1, 4, 0, 0, 0]);
    });
  });

  it("G-3 A: a 1200px rule hides the dots, while no top-level rule does", () => {
    const probe = document.createElement("span");
    probe.className = "day-dots";
    document.body.append(probe);

    const narrow = rulesFor(probe, "display", "(max-width: 1200px)");
    expect(narrow.map((rule) => declared(rule, "display"))).toContain("none");
    expect(rulesFor(probe, "display", null).map((rule) => declared(rule, "display"))).not.toContain("none");
    probe.remove();
  });
});
