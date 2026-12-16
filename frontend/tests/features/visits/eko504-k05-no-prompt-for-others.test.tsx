import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { navigateTo } from "../../../src/routing/location";
import { VISITS_PERIOD_URL } from "../../support/calendar-link-http";
import {
  awaiting,
  DECISION_BADGE,
  openPrompted,
  PROMPT,
  promptReads,
  visitView,
  writes,
} from "../../support/decision-http";
import { FARM, ORCHARD, visit } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04 K-05, SPA half (VIS-11): a session without `rep` (manager only, administrator only) is
// never prompted and never asks the prompt read, on any page; the manager still sees the EKO-5-03
// "decision" badge on the rep's visit V. The stub would answer V if asked, so a session that asked
// would show it. Contrast (one element, `rep`): a rep holding `manager` asks and is prompted for
// the visit the server reports as its own. Which visits are its own is the server's (backend K-05).
inDeviceZone();

const V = visit("2026-12-04T11:00:00Z", "2026-12-04T12:00:00Z", "awaiting_decision", ORCHARD);
const W = visit("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z", "awaiting_decision", FARM);

const PAGES = [
  ["/", "Pulpit"],
  ["/moj-dzien", "Mój dzień"],
  ["/klienci", "Klienci"],
  ["/wizyty", "Wizyty"],
  ["/zadania", "Zadania"],
  [`/wizyty/${V.id}`, ORCHARD.name],
] as const;

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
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

function open(href: string, roles: SessionInfo["roles"], prompted = awaiting(V)) {
  const app = openPrompted(href, prompted, {
    roles,
    routes: {
      ...visitView(V),
      [`GET ${VISITS_PERIOD_URL}`]: { status: 200, body: { items: [V] } },
    },
  });
  close = app.unmount;
  return app;
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 50));
  });
}

describe("K-05: no prompt for a session without rep", () => {
  it.each([[["manager"]], [["administrator"]]] as const)("%j: no prompt read and no prompt on any page", async (roles) => {
    const app = open("/", [...roles]);

    for (const [index, [path, heading]] of PAGES.entries()) {
      if (index > 0) {
        act(() => {
          navigateTo(path);
        });
      }
      expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
      await settle();
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    }
    expect(promptReads(app.calls)).toBe(0);
    expect(writes(app.calls)).toEqual([]);
  });

  it("the manager still sees the decision badge on the rep's visit", async () => {
    open("/wizyty", ["manager"]);

    const board = await screen.findByRole("region", { name: "Wizyty w tygodniu" });
    await within(board).findByRole("heading", { name: ORCHARD.name });
    expect(within(board).getByText(DECISION_BADGE)).toBeVisible();
    await settle();
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
  });
});

describe("K-05 contrast: a rep holding manager is prompted for its own visit", () => {
  it("asks the prompt read and shows the visit it answers", async () => {
    const app = open("/wizyty", ["rep", "manager"], awaiting(W));

    const prompt = await screen.findByRole("region", { name: PROMPT });
    expect(within(prompt).getByText(FARM.name)).toBeVisible();
    expect(within(prompt).queryByText(ORCHARD.name)).toBeNull();
    expect(promptReads(app.calls)).toBeGreaterThan(0);
  });

  it("a rep holding administrator is prompted as a rep", async () => {
    open("/", ["rep", "administrator"], awaiting(W));

    expect(within(await screen.findByRole("region", { name: PROMPT })).getByText(FARM.name)).toBeVisible();
  });
});
