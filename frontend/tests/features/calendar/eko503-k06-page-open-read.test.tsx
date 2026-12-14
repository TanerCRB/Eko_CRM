import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import type { LinkStatusRead } from "../../../src/api/calendarLink";
import { pageNavigation } from "../../../src/api/navigation";
import {
  LINK_READ_URL,
  LINK_URL,
  openApp,
  problem,
  VISITS_PERIOD_URL,
  VISITS_URL,
  type CalendarReply,
  type CalendarSource,
  type SentRequest,
} from "../../support/calendar-link-http";
import { visit } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-03 K-06, the SPA half under gate-1 Q-1 A: for a `rep` session, opening a screen that shows
// visits (Wizyty, My day, the visit's own view), by load or by in-app navigation, sends the
// page-open request; when the read it started completes (the link status's `last_read_at`
// advances), the screen reads its visit data again and shows the new time without a reload.
// Screens that show no visits (Zadania, Pulpit, Klienci, Kalendarz Google) and the shell send
// nothing (M36); a session without `rep` sends nothing. An answer `started: false`, a refusal or a
// failure leaves the screen as it was. The page entry is mounted, providers and all, with the
// clock frozen at 2026-12-03 12:00Z (13:00 Warsaw). Synthetic values only (ADR-0005).
inDeviceZone();

const BEFORE = "2026-12-03T11:50:00Z";
const AFTER = "2026-12-03T12:00:03Z";
// Today in Warsaw, so My day's agenda, the week and the visit's own view all show it.
const OLD = visit("2026-12-03T14:00:00Z", "2026-12-03T15:00:00Z", "planned");
const MOVED = { ...OLD, starts_at: "2026-12-03T16:00:00Z", ends_at: "2026-12-03T17:00:00Z", moved: true };
const OLD_TIME = "15:00 – 16:00";
const NEW_TIME = "17:00 – 18:00";
const NOTES: CalendarReply = { status: 200, raw: JSON.stringify({ items: [] }) };

const VISIT_SCREENS = [
  ["Mój dzień", "/moj-dzien"],
  ["Wizyty", "/wizyty"],
  ["the visit's own view", `/wizyty/${OLD.id}`],
] as const;

let close: (() => void) | undefined;
let assign: MockInstance<(url: string) => void>;

beforeAll(async () => {
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
  await import("../../../src/features/KalendarzGoogle");
});

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function linked(lastReadAt?: string): CalendarReply {
  const body: LinkStatusRead =
    lastReadAt === undefined ? { status: "linked" } : { status: "linked", last_read_at: lastReadAt };
  return { status: 200, body };
}

function pathOf(call: SentRequest): string {
  return new URL(call.url, "http://localhost").pathname;
}

function readRequests(calls: readonly SentRequest[]): SentRequest[] {
  return calls.filter((call) => pathOf(call) === LINK_READ_URL);
}

function statusReads(calls: readonly SentRequest[]): number {
  return calls.filter((call) => call.method === "GET" && pathOf(call) === LINK_URL).length;
}

function visitReads(calls: readonly SentRequest[]): number {
  return calls.filter(
    (call) =>
      call.method === "GET" &&
      (pathOf(call) === VISITS_PERIOD_URL || pathOf(call) === `${VISITS_URL}/${OLD.id}`),
  ).length;
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 120));
  });
}

async function wait(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

// The app with the planted visit served on every visit read; `visits` may change the answer.
function open(
  href: string,
  {
    status = linked(BEFORE),
    read = { status: 200, body: { started: false } },
    visits = () => ({ status: 200, body: { items: [OLD] } }),
    roles = ["rep"],
  }: {
    status?: CalendarSource;
    read?: CalendarSource;
    visits?: () => { status: 200; body: { items: (typeof OLD)[] } };
    roles?: SessionInfo["roles"];
  } = {},
) {
  const app = openApp(href, status, {
    roles,
    routes: {
      [`POST ${LINK_READ_URL}`]: read,
      [`GET ${VISITS_PERIOD_URL}`]: () => Promise.resolve(visits()),
      [`GET ${VISITS_URL}`]: () => Promise.resolve(visits()),
      [`GET ${VISITS_URL}/${OLD.id}`]: () => {
        const [item] = visits().body.items;
        return Promise.resolve(item === undefined ? problem(404, "not found") : { status: 200, body: item });
      },
      [`GET ${VISITS_URL}/${OLD.id}/notes`]: NOTES,
    },
  });
  close = app.unmount;
  return app;
}

describe("K-06 (Q-1 A): opening a screen that shows visits sends the page-open request", () => {
  it.each(VISIT_SCREENS)("%s, loaded by URL, sends exactly one request with the body {}", async (_, href) => {
    const { calls } = open(href);

    await screen.findByRole("heading", { level: 1 });
    await waitFor(() => {
      expect(readRequests(calls)).toHaveLength(1);
    });
    await settle();
    expect(readRequests(calls).map(({ method, body }) => ({ method, body }))).toEqual([
      { method: "POST", body: {} },
    ]);
  });

  it("each in-app navigation to such a screen sends one, and the screens between send none", async () => {
    const { calls } = open("/");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    const navigation = () => screen.getByRole("navigation", { name: "Nawigacja główna" });
    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await settle();
    expect(readRequests(calls)).toHaveLength(0);

    await user.click(within(navigation()).getByRole("link", { name: "Wizyty" }));
    await screen.findByRole("heading", { level: 1, name: "Wizyty" });
    await waitFor(() => {
      expect(readRequests(calls)).toHaveLength(1);
    });

    await user.click(within(navigation()).getByRole("link", { name: "Mój dzień" }));
    await screen.findByRole("heading", { level: 1, name: "Mój dzień" });
    await waitFor(() => {
      expect(readRequests(calls)).toHaveLength(2);
    });

    await user.click(await screen.findByRole("link", { name: /^Szczegóły i notatki/ }));
    await screen.findByRole("heading", { level: 1, name: OLD.customer.name });
    await waitFor(() => {
      expect(readRequests(calls)).toHaveLength(3);
    });

    await user.click(within(navigation()).getByRole("link", { name: "Zadania" }));
    await screen.findByRole("heading", { level: 1, name: "Zadania" });
    await settle();
    expect(readRequests(calls)).toHaveLength(3);
  });

  it("switching the Wizyty layout is not a page open: no second request", async () => {
    const { calls } = open("/wizyty");
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    await waitFor(() => {
      expect(readRequests(calls)).toHaveLength(1);
    });

    await user.click(screen.getByRole("button", { name: "Wszystkie wizyty" }));
    await screen.findByRole("region", { name: "Wszystkie wizyty" });
    await settle();
    expect(readRequests(calls)).toHaveLength(1);
  });

  it("a session without rep sends nothing on a screen that shows visits", async () => {
    const { calls } = open("/wizyty", { roles: ["manager"] });

    await screen.findByRole("heading", { level: 1, name: "Wizyty" });
    await screen.findByText(OLD_TIME);
    await settle();
    expect(readRequests(calls)).toEqual([]);
  });
});

describe("K-06 contrast (M36): a screen that shows no visits sends nothing", () => {
  it.each([
    ["Zadania", "/zadania"],
    ["Pulpit", "/"],
    ["Klienci", "/klienci"],
    ["Kalendarz Google", "/kalendarz-google"],
  ])("%s, loaded by URL, sends no page-open request", async (heading, href) => {
    const { calls } = open(href);

    await screen.findByRole("heading", { level: 1, name: heading });
    await waitFor(() => {
      expect(statusReads(calls)).toBeGreaterThan(0);
    });
    await settle();
    expect(readRequests(calls)).toEqual([]);
  });
});

describe("K-06: when the read completes, the screen shows the new time without a reload", () => {
  it.each(VISIT_SCREENS)("%s re-reads its visits once last_read_at advances", async (_, href) => {
    let applied = false;
    let requested = false;
    let readsSinceRequest = 0;
    const app = open(href, {
      // Every read before the request, and the first one after it, still see the earlier read.
      status: () => {
        if (requested) {
          readsSinceRequest += 1;
        }
        if (readsSinceRequest < 2) {
          return Promise.resolve(linked(BEFORE));
        }
        applied = true;
        return Promise.resolve(linked(AFTER));
      },
      read: () => {
        requested = true;
        return Promise.resolve({ status: 200, body: { started: true } });
      },
      visits: () => ({ status: 200, body: { items: [applied ? MOVED : OLD] } }),
    });

    expect(await screen.findByText(OLD_TIME, { exact: false })).toBeVisible();
    await waitFor(() => {
      expect(readRequests(app.calls)).toHaveLength(1);
    });
    const readsBefore = visitReads(app.calls);

    await wait(2000);
    await settle();
    expect(screen.queryByText(NEW_TIME, { exact: false })).toBeNull();
    expect(visitReads(app.calls)).toBe(readsBefore);

    await wait(2000);
    expect(await screen.findByText(NEW_TIME, { exact: false })).toBeVisible();
    expect(screen.queryByText(OLD_TIME, { exact: false })).toBeNull();
    expect(visitReads(app.calls)).toBeGreaterThan(readsBefore);
    expect(assign).not.toHaveBeenCalled();

    // Done once the new read was seen: no further status reads.
    const statusAfter = statusReads(app.calls);
    await wait(10000);
    expect(statusReads(app.calls)).toBe(statusAfter);
  });

  it("a last_read_at absent before the request and present after it counts as advanced", async () => {
    let requested = false;
    let applied = false;
    open("/wizyty", {
      status: () => {
        if (!requested) {
          return Promise.resolve(linked());
        }
        applied = true;
        return Promise.resolve(linked(AFTER));
      },
      read: () => {
        requested = true;
        return Promise.resolve({ status: 200, body: { started: true } });
      },
      visits: () => ({ status: 200, body: { items: [applied ? MOVED : OLD] } }),
    });

    expect(await screen.findByText(OLD_TIME)).toBeVisible();
    await wait(2000);
    expect(await screen.findByText(NEW_TIME)).toBeVisible();
  });

  it("a read that never completes stops being awaited after a bounded number of status reads", async () => {
    const app = open("/wizyty", {
      status: linked(BEFORE),
      read: { status: 200, body: { started: true } },
    });

    await screen.findByText(OLD_TIME);
    await waitFor(() => {
      expect(readRequests(app.calls)).toHaveLength(1);
    });
    const readsBefore = visitReads(app.calls);
    const statusAtRequest = statusReads(app.calls);
    await wait(60000);
    const statusAfterMinute = statusReads(app.calls);
    expect(statusAfterMinute - statusAtRequest).toBeGreaterThan(0);
    expect(statusAfterMinute - statusAtRequest).toBeLessThanOrEqual(15);
    await wait(60000);
    expect(statusReads(app.calls)).toBe(statusAfterMinute);
    expect(visitReads(app.calls)).toBe(readsBefore);
    expect(screen.getByText(OLD_TIME)).toBeVisible();
  });
});

describe("K-06: an answer that starts no read never breaks the screen", () => {
  it.each<[string, CalendarReply]>([
    ["started: false (inside the 30 s, or no working link)", { status: 200, body: { started: false } }],
    ["a 403", problem(403, "not permitted")],
    ["a 500", problem(500, "error")],
    ["a dropped connection", "network-error"],
  ])("%s: the visits stay shown, no alert, and the status is not read again", async (_, read) => {
    const app = open("/wizyty", { read });

    expect(await screen.findByText(OLD_TIME)).toBeVisible();
    await waitFor(() => {
      expect(readRequests(app.calls)).toHaveLength(1);
    });
    const statusAfterRequest = statusReads(app.calls);
    await wait(10000);
    expect(statusReads(app.calls)).toBe(statusAfterRequest);
    expect(screen.getByText(OLD_TIME)).toBeVisible();
    expect(within(screen.getByRole("main")).queryByRole("alert")).toBeNull();
  });
});

// Assumption A-01 (gate 2): the request is sent only once the shell's link-status read for this
// arrival says `linked`; without a working link the backend would answer `started: false` anyway,
// and the EKO-5-01 K-04 test of a not-linked page (no link call other than a GET) stays as it is.
describe("A-01: no page-open request without a working link", () => {
  it.each<[string, CalendarReply]>([
    ["not linked", { status: 200, body: { status: "not_linked" } }],
    ["held", { status: 200, body: { status: "held" } }],
    ["access lost", { status: 200, body: { status: "access_lost" } }],
    ["a failed status read", problem(500, "error")],
  ])("%s: the visits are shown and no request is sent", async (_, status) => {
    const app = open("/wizyty", { status });

    expect(await screen.findByText(OLD_TIME)).toBeVisible();
    await waitFor(() => {
      expect(statusReads(app.calls)).toBeGreaterThan(0);
    });
    await settle();
    expect(readRequests(app.calls)).toEqual([]);
  });

  it("contrast: the same screen with the link linked sends one", async () => {
    const app = open("/wizyty", { status: linked(BEFORE) });

    expect(await screen.findByText(OLD_TIME)).toBeVisible();
    await waitFor(() => {
      expect(readRequests(app.calls)).toHaveLength(1);
    });
  });
});
