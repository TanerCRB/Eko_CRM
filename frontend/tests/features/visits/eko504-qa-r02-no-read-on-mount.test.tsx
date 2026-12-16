import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import {
  type CalendarReply,
  type CalendarSource,
  type SentRequest,
  SESSION_URL,
  VISITS_PERIOD_URL,
} from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  DECISION_BADGE,
  decisionUrl,
  openPrompted,
  PROMPT,
} from "../../support/decision-http";
import { ORCHARD, visit, VISITS_URL } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04, Reviewer R-02, QA: the decision signal re-reads a visit screen only after a decision,
// never when the screen mounts. `eko142-k06` compares the set of request kinds a walk sends with
// those of direct opens, so a doubled read on every mount passes it; these tests count. Each
// screen is opened with a visit in Awaiting decision and the prompt up, and nothing decided: the
// screen's own read leaves once per mount of the page entry. The entry mounts under StrictMode,
// which runs every mount effect twice in development, so the unit is the session read, which the
// session gate sends once per mount. Contrast (one element: a decision accepted in the prompt):
// the same screen reads its visits again, once. The device is in New York; "now" is 3 Dec 2026.
inDeviceZone();

const V = visit("2026-12-03T14:00:00Z", "2026-12-03T15:00:00Z", "awaiting_decision", ORCHARD);
const CANCELLED: Visit = { ...V, state: "cancelled" };

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(href: string) {
  let current: Visit = V;
  let prompted = true;
  const list = (): Promise<CalendarReply> => Promise.resolve(awaiting(current));
  const routes: Record<string, CalendarSource> = {
    [`GET ${VISITS_PERIOD_URL}`]: list,
    [`GET ${VISITS_URL}`]: list,
    [`GET ${VISITS_URL}/${V.id}`]: () => Promise.resolve({ status: 200, body: current }),
    [`GET ${VISITS_URL}/${V.id}/notes`]: { status: 200, raw: JSON.stringify({ items: [] }) },
    [`POST ${decisionUrl(V.id, "cancel")}`]: () => {
      current = CANCELLED;
      prompted = false;
      return Promise.resolve({ status: 200, body: CANCELLED });
    },
  };
  const app = openPrompted(
    href,
    () => Promise.resolve(prompted ? awaiting(V) : awaiting()),
    { routes },
  );
  close = app.unmount;
  return { ...app, user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) }) };
}

function reads(calls: readonly SentRequest[], url: string): number {
  return calls.filter((call) => call.method === "GET" && call.url.split("?")[0] === url).length;
}

async function settled() {
  await screen.findByRole("region", { name: PROMPT });
  await waitFor(() => {
    expect(within(screen.getByRole("main")).getByText(DECISION_BADGE)).toBeVisible();
  });
  await act(async () => {
    await new Promise((done) => setTimeout(done, 120));
  });
}

// Name, address, the screen's own read, and how many such reads one mount sends (My day reads
// its agenda day and its week).
const SCREENS: [string, string, string, number][] = [
  ["Wizyty", "/wizyty", VISITS_PERIOD_URL, 1],
  ["the visit's own view", `/wizyty/${V.id}`, `${VISITS_URL}/${V.id}`, 1],
  ["My day", "/moj-dzien", VISITS_PERIOD_URL, 2],
];

function mounts(calls: readonly SentRequest[]): number {
  return reads(calls, SESSION_URL);
}

describe("R-02 (QA): the decision signal reads nothing when a screen mounts", () => {
  it.each(SCREENS)(
    "%s, opened with nothing decided, reads its visits once per mount",
    async (_name, href, url, perMount) => {
      const { calls } = open(href);
      await settled();

      expect(mounts(calls)).toBeGreaterThan(0);
      expect(reads(calls, url)).toBe(mounts(calls) * perMount);
    },
  );

  it.each(SCREENS)(
    "contrast: %s reads its visits again, once, after a cancel for good in the prompt",
    async (_name, href, url, perMount) => {
      const { calls, user } = open(href);
      await settled();
      const before = reads(calls, url);
      const prompt = screen.getByRole("region", { name: PROMPT });

      await user.click(within(prompt).getByRole("button", { name: CANCEL_FOR_GOOD }));
      const dialog = await screen.findByRole("dialog", { name: "Odwołać wizytę na dobre?" });
      await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
      await waitFor(() => {
        expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
      });
      await act(async () => {
        await new Promise((done) => setTimeout(done, 120));
      });

      expect(reads(calls, url)).toBe(before + perMount);
    },
  );
});
