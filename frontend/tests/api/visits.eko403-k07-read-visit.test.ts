import { afterEach, describe, expect, it, vi } from "vitest";
import { readVisit } from "../../src/api/visits";
import { stubNoteApi, VISIT_ID, visitOn } from "../support/notes-http";
import { inDeviceZone } from "../support/zone";

// EKO-4-03 K-07: the visit's own view reads one visit through the contract; a visit outside the
// caller's scope (404) is told apart from a failed read, and an answer outside the contract fails.
inDeviceZone();

afterEach(() => {
  vi.unstubAllGlobals();
});

const URL = `/api/visits/${VISIT_ID}`;

describe("K-07: one visit is read for its own view", () => {
  it("a visit the caller may read is returned as answered", async () => {
    const cancelled = visitOn("cancelled");
    stubNoteApi({ [`GET ${URL}`]: { status: 200, body: cancelled } });
    expect(await readVisit(VISIT_ID)).toEqual({ kind: "found", visit: cancelled });
  });

  it("404 is not found; 500 and an answer outside the contract are failures", async () => {
    stubNoteApi({ [`GET ${URL}`]: { status: 404, body: { detail: "not found" } } });
    expect(await readVisit(VISIT_ID)).toEqual({ kind: "notFound" });

    stubNoteApi({ [`GET ${URL}`]: { status: 500, body: { detail: "error" } } });
    expect(await readVisit(VISIT_ID)).toEqual({ kind: "failed" });

    stubNoteApi({
      [`GET ${URL}`]: { status: 200, raw: JSON.stringify({ ...visitOn("held"), state: "gone" }) },
    });
    expect(await readVisit(VISIT_ID)).toEqual({ kind: "failed" });
  });

  it("an identifier that is not a UUID sends nothing", async () => {
    const { calls } = stubNoteApi({});
    expect(await readVisit("nowa")).toEqual({ kind: "notFound" });
    expect(calls).toEqual([]);
  });
});
