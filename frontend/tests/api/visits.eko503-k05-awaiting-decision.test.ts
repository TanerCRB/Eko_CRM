import { afterEach, describe, expect, it, vi } from "vitest";
import { cancelVisit, listVisitPeriod, listVisits, readVisit } from "../../src/api/visits";
import { listed, periodUrl, stubVisitApi, visit, VISITS_URL } from "../support/visits-http";
import { inDeviceZone } from "../support/zone";

// EKO-5-03 K-05 (e), the typed client: every visit answer may carry the state `awaiting_decision`
// (ADR-0004 addendum, draft section 10). Exactly that one value is accepted besides the three the
// client knew; any other still makes the answer a failure (M25, M26). Synthetic values only.
inDeviceZone();

afterEach(() => {
  vi.unstubAllGlobals();
});

const awaiting = visit("2026-12-04T09:00:00Z", "2026-12-04T10:00:00Z", "awaiting_decision");
const planned = visit("2026-12-04T11:00:00Z", "2026-12-04T12:00:00Z", "planned");

describe("K-05 (e): the client accepts an Awaiting-decision visit", () => {
  it("the all-visits list keeps an Awaiting-decision visit beside a Planned one", async () => {
    stubVisitApi({ [`GET ${VISITS_URL}`]: listed(awaiting, planned) });
    expect(await listVisits()).toEqual({ kind: "listed", visits: [awaiting, planned] });
  });

  it("the period list keeps it too", async () => {
    stubVisitApi({ [`GET ${periodUrl("2026-12-04", "2026-12-04")}`]: listed(planned, awaiting) });
    expect(await listVisitPeriod({ first: "2026-12-04", last: "2026-12-04" })).toEqual({
      kind: "listed",
      visits: [planned, awaiting],
    });
  });

  it("one visit read for its own view is found in that state", async () => {
    stubVisitApi({ [`GET ${VISITS_URL}/${awaiting.id}`]: { status: 200, body: awaiting } });
    expect(await readVisit(awaiting.id)).toEqual({ kind: "found", visit: awaiting });
  });

  it("a change answer in that state is a change (an edit keeps the visit Awaiting decision, C-4)", async () => {
    stubVisitApi({ [`POST ${VISITS_URL}/${awaiting.id}/cancel`]: { status: 200, body: awaiting } });
    expect(await cancelVisit(awaiting.id)).toEqual({ kind: "changed", visit: awaiting });
  });
});

describe("K-05 (e) contrast: any other state value still fails closed", () => {
  it.each([
    ["the badge's own name", "decision"],
    ["a different case", "Awaiting_decision"],
    ["a space for the underscore", "awaiting decision"],
    ["a hyphen for the underscore", "awaiting-decision"],
    ["a trailing space", "awaiting_decision "],
    ["a prefix of it", "awaiting"],
    ["an empty string", ""],
  ])("%s (%j) makes the list a failure, its other visits included", async (_, state) => {
    const item = { ...awaiting, state };
    stubVisitApi({
      [`GET ${VISITS_URL}`]: { status: 200, raw: JSON.stringify({ items: [planned, item] }) },
    });
    expect(await listVisits()).toEqual({ kind: "failed" });
  });

  it("an unknown state on the visit's own read is a failure, not a found visit", async () => {
    stubVisitApi({
      [`GET ${VISITS_URL}/${awaiting.id}`]: {
        status: 200,
        raw: JSON.stringify({ ...awaiting, state: "awaiting" }),
      },
    });
    expect(await readVisit(awaiting.id)).toEqual({ kind: "failed" });
  });
});
