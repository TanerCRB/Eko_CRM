import { afterEach, describe, expect, it, vi } from "vitest";
import { cancelVisit, listVisits, readVisit } from "../../src/api/visits";
import { stubVisitApi, visit, VISITS_URL } from "../support/visits-http";
import { inDeviceZone } from "../support/zone";

// EKO-5-02 G-2 A (contract half): every visit answer carries the stored `unsynchronised` flag,
// and the client reads it as sent. The flag is not shown on any screen in this task (Out of
// scope: the Unsynchronised badge). Synthetic values only (ADR-0005).
inDeviceZone();

afterEach(() => {
  vi.unstubAllGlobals();
});

const PLANNED = visit("2026-12-10T08:00:00Z", "2026-12-10T09:00:00Z", "planned");

describe("G-2 A: the client reads the Unsynchronised flag of every visit answer", () => {
  it("a list item flagged Unsynchronised is read as flagged, its neighbour as not", async () => {
    const flagged = { ...PLANNED, unsynchronised: true };
    const clear = visit("2026-12-11T08:00:00Z", "2026-12-11T09:00:00Z", "planned");
    stubVisitApi({ [`GET ${VISITS_URL}`]: { status: 200, raw: JSON.stringify({ items: [flagged, clear] }) } });

    const result = await listVisits();

    expect(result).toEqual({ kind: "listed", visits: [flagged, { ...clear, unsynchronised: false }] });
  });

  it("a single read and a write's own answer carry the flag the server stored", async () => {
    const flagged = { ...PLANNED, unsynchronised: true };
    const cancelled = { ...flagged, state: "cancelled" };
    stubVisitApi({
      [`GET ${VISITS_URL}/${PLANNED.id}`]: { status: 200, raw: JSON.stringify(flagged) },
      [`POST ${VISITS_URL}/${PLANNED.id}/cancel`]: { status: 200, raw: JSON.stringify(cancelled) },
    });

    expect(await readVisit(PLANNED.id)).toEqual({ kind: "found", visit: flagged });
    expect(await cancelVisit(PLANNED.id)).toEqual({ kind: "changed", visit: cancelled });
  });

  it.each([
    ["written as text", "true"],
    ["as null", null],
    ["as a number", 1],
  ])("an item with the flag %s makes the list a failure", async (_, broken) => {
    const item = { ...PLANNED, unsynchronised: broken };
    stubVisitApi({ [`GET ${VISITS_URL}`]: { status: 200, raw: JSON.stringify({ items: [item] }) } });

    expect(await listVisits()).toEqual({ kind: "failed" });
  });
});
