import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { offeredActions } from "../../../src/features/visits/offers";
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
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-5-03 K-05 (e) and gate-1 Q-8 A: every screen that lists or shows visits renders an answer
// holding an Awaiting-decision visit with the existing "decision" badge, offers it no action, and
// renders the other visits of the same answer with theirs. My day counts it as a strip dot and
// never makes it the next-visit card. Contrast (M25, M26): the same answer with an unknown state
// shows the screen's failure state. A `rep` session, so an offered action would be shown. The
// device is in New York; synthetic values only (ADR-0005).
inDeviceZone();

const TODAY = "2026-10-24";
const NOW = "2026-10-24T08:00:00Z";
const DECISION = "Oczekuje na decyzję";
const ACTION_NAMES = /^(Zmień termin|Usuń wizytę|Wizyta nie odbyła się)/;

const PASIEKA = { ...ORCHARD, id: "6f2a3d4c-5e6f-4a7b-8c9d-0e1f2a3b4c5d", name: "Pasieka Na Wzgórzu" };
// The earliest visit of today, so a next-visit rule that took any non-cancelled visit would pick it.
const AWAITING = visit("2026-10-24T09:00:00Z", "2026-10-24T10:00:00Z", "awaiting_decision", ORCHARD);
const PLANNED = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM);
const HELD_EARLIER = visit("2026-10-21T09:00:00Z", "2026-10-21T10:00:00Z", "held", PASIEKA);
const AWAITING_TOMORROW = visit(
  "2026-10-25T09:00:00Z",
  "2026-10-25T10:00:00Z",
  "awaiting_decision",
  { ...PASIEKA, id: "7a8b9c0d-1e2f-4a3b-8c4d-5e6f7a8b9c0d", name: "Ferma Za Rzeką" },
);

function session(): SessionInfo {
  return { subject: "synthetic-subject-0503", name: "Anna Testowa", roles: ["rep"] };
}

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

function open(href: string, routes: Record<string, ReplySource>) {
  clockAt(NOW);
  const stub = stubVisitApi(routes);
  window.history.replaceState(null, "", href);
  render(
    <SessionContext value={session()}>
      <App />
    </SessionContext>,
  );
  return stub;
}

// A list answer whose second item carries `state` as given, written as text so no contracts-layer
// type vouches for it.
function rawList(items: readonly Visit[], state: string): ReplySource {
  const [first, second, ...rest] = items;
  return {
    status: 200,
    raw: JSON.stringify({ items: [first, { ...second, state }, ...rest] }),
  };
}

function rowOf(scope: HTMLElement, name: string): HTMLElement {
  const found = within(scope)
    .getAllByRole("listitem")
    .find((item) => within(item).queryByRole("heading", { name }) !== null);
  if (found === undefined) {
    throw new Error(`no row for ${name}`);
  }
  return found;
}

function actionNames(scope: HTMLElement): string[] {
  return within(scope)
    .queryAllByRole("button", { name: ACTION_NAMES })
    .map((button) => button.textContent);
}

const WEEK = periodUrl("2026-10-19", "2026-10-25");

describe("K-05 (e): offeredActions", () => {
  it("offers nothing on an Awaiting-decision visit (M27)", () => {
    expect(offeredActions(AWAITING)).toEqual([]);
  });

  it("contrast: the same visit Planned offers move and delete", () => {
    expect(offeredActions({ ...AWAITING, state: "planned" })).toEqual(["move", "remove"]);
  });
});

describe("K-05 (e): Wizyty, the week", () => {
  it("shows the decision badge with no action, and the other visits with theirs", async () => {
    open("/wizyty", { [`GET ${WEEK}`]: listed(HELD_EARLIER, AWAITING, PLANNED) });

    const board = await screen.findByRole("region", { name: "Wizyty w tygodniu" });
    await within(board).findByRole("heading", { name: ORCHARD.name });
    const awaiting = rowOf(board, ORCHARD.name);
    expect(within(awaiting).getByText(DECISION)).toBeVisible();
    expect(actionNames(awaiting)).toEqual([]);
    expect(actionNames(rowOf(board, FARM.name))).toEqual(["Zmień termin", "Usuń wizytę"]);
    expect(actionNames(rowOf(board, PASIEKA.name))).toEqual(["Wizyta nie odbyła się"]);
    expect(within(rowOf(board, FARM.name)).queryByText(DECISION)).toBeNull();
  });

  it("contrast: the same answer with an unknown state shows the failure, not the visits", async () => {
    open("/wizyty", { [`GET ${WEEK}`]: rawList([HELD_EARLIER, AWAITING, PLANNED], "awaiting") });

    expect(await screen.findByText("Nie udało się wczytać wizyt.")).toBeVisible();
    expect(screen.queryByRole("heading", { name: FARM.name })).toBeNull();
  });
});

describe("K-05 (e): Wizyty, every visit", () => {
  it("shows the decision badge with no action, and the other visits with theirs", async () => {
    open("/wizyty", { [`GET ${WEEK}`]: listed(), [`GET ${VISITS_URL}`]: listed(AWAITING, PLANNED) });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });

    await user.click(await screen.findByRole("button", { name: "Wszystkie wizyty" }));
    const all = await screen.findByRole("region", { name: "Wszystkie wizyty" });
    await within(all).findByRole("heading", { name: ORCHARD.name });
    const awaiting = rowOf(all, ORCHARD.name);
    expect(within(awaiting).getByText(DECISION)).toBeVisible();
    expect(actionNames(awaiting)).toEqual([]);
    expect(actionNames(rowOf(all, FARM.name))).toEqual(["Zmień termin", "Usuń wizytę"]);
  });
});

describe("K-05 (e) and Q-8 A: My day", () => {
  function day(strip: ReplySource, today: ReplySource): Record<string, ReplySource> {
    return {
      [`GET ${periodUrl(TODAY, "2026-10-28")}`]: strip,
      [`GET ${periodUrl(TODAY, TODAY)}`]: today,
    };
  }

  it("lists the Awaiting-decision visit with its badge and no action; the Planned one is the next visit", async () => {
    open("/moj-dzien", day(listed(AWAITING, PLANNED), listed(AWAITING, PLANNED)));

    const next = await screen.findByRole("article", { name: "Najbliższa wizyta" });
    expect(within(next).getByRole("heading", { name: FARM.name })).toBeVisible();
    expect(actionNames(next)).toEqual(["Zmień termin", "Usuń wizytę"]);
    const agenda = screen.getByRole("list", { name: "Agenda dnia" });
    const awaiting = rowOf(agenda, ORCHARD.name);
    expect(within(awaiting).getByText(DECISION)).toBeVisible();
    expect(actionNames(awaiting)).toEqual([]);
  });

  it("Q-8 A: a day holding only an Awaiting-decision visit has no next-visit card", async () => {
    open("/moj-dzien", day(listed(AWAITING), listed(AWAITING)));

    const agenda = await screen.findByRole("list", { name: "Agenda dnia" });
    expect(within(rowOf(agenda, ORCHARD.name)).getByText(DECISION)).toBeVisible();
    expect(screen.queryByRole("article", { name: "Najbliższa wizyta" })).toBeNull();
  });

  it("Q-8 A: an Awaiting-decision visit counts as a strip dot, today and on another day", async () => {
    open("/moj-dzien", day(listed(AWAITING, PLANNED, AWAITING_TOMORROW), listed(AWAITING, PLANNED)));

    const found = await screen.findAllByText(/^\d+ wizyt/);
    expect(found.map((count) => count.textContent)).toEqual([
      "2 wizyty",
      "1 wizyta",
      "0 wizyt",
      "0 wizyt",
      "0 wizyt",
    ]);
  });

  it("contrast: the same day with an unknown state shows the failure, not the visits", async () => {
    open("/moj-dzien", day(rawList([PLANNED, AWAITING], "decision"), rawList([PLANNED, AWAITING], "decision")));

    expect(await screen.findByText("Nie udało się wczytać wizyt.")).toBeVisible();
    expect(screen.getByText("Nie udało się wczytać liczby wizyt w tych dniach.")).toBeVisible();
    expect(screen.queryByRole("article", { name: "Najbliższa wizyta" })).toBeNull();
  });
});

describe("K-05 (e): the visit's own view", () => {
  const notes = { status: 200 as const, raw: JSON.stringify({ items: [] }) };

  it("shows the decision badge and offers no action", async () => {
    open(`/wizyty/${AWAITING.id}`, {
      [`GET ${VISITS_URL}/${AWAITING.id}`]: { status: 200, body: AWAITING },
      [`GET ${VISITS_URL}/${AWAITING.id}/notes`]: notes,
    });

    expect(await screen.findByRole("heading", { level: 1, name: ORCHARD.name })).toBeVisible();
    const main = screen.getByRole("main");
    expect(within(main).getByText(DECISION)).toBeVisible();
    expect(actionNames(main)).toEqual([]);
  });

  it("contrast: the same visit Planned offers its actions", async () => {
    open(`/wizyty/${AWAITING.id}`, {
      [`GET ${VISITS_URL}/${AWAITING.id}`]: { status: 200, body: { ...AWAITING, state: "planned" } },
      [`GET ${VISITS_URL}/${AWAITING.id}/notes`]: notes,
    });

    expect(await screen.findByRole("heading", { level: 1, name: ORCHARD.name })).toBeVisible();
    expect(actionNames(screen.getByRole("main"))).toEqual(["Zmień termin", "Usuń wizytę"]);
  });

  it("contrast: an unknown state is a failed read, not a visit", async () => {
    open(`/wizyty/${AWAITING.id}`, {
      [`GET ${VISITS_URL}/${AWAITING.id}`]: {
        status: 200,
        raw: JSON.stringify({ ...AWAITING, state: "awaiting-decision" }),
      },
    });

    expect(await screen.findByText("Nie udało się wczytać wizyty.")).toBeVisible();
    expect(screen.queryByRole("heading", { name: ORCHARD.name })).toBeNull();
  });
});
