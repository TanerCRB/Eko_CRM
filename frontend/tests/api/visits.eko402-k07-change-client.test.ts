import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cancelVisit,
  editVisit,
  listVisits,
  rescheduleVisit,
  type Visit,
  type VisitChangeInput,
  type VisitTimesInput,
} from "../../src/api/visits";
import { stubVisitApi, visit, VISITS_URL, type VisitReply } from "../support/visits-http";
import { inDeviceZone } from "../support/zone";

// EKO-4-02 K-07, the typed client half: the edit, the reschedule and the cancel send the wall time
// as typed to their own operations, their answers are read through the contract, and a list holding
// `cancelled` and `moved` is read, while an unknown state or a malformed `moved` fails it closed.
// Synthetic values only (ADR-0005).
inDeviceZone();

afterEach(() => {
  vi.unstubAllGlobals();
});

const PLANNED = visit("2026-10-24T08:00:00Z", "2026-10-24T09:00:00Z", "planned");
const EDIT_URL = `${VISITS_URL}/${PLANNED.id}`;
const RESCHEDULE_URL = `${VISITS_URL}/${PLANNED.id}/reschedule`;
const CANCEL_URL = `${VISITS_URL}/${PLANNED.id}/cancel`;

const times: VisitTimesInput = {
  start: { date: "2026-10-25", time: "02:30" },
  end: { date: "2026-10-25", time: "03:30" },
};
const change: VisitChangeInput = { ...times, own_address: "Łąkowa 3" };

describe("K-07: the client reads `cancelled` and `moved`, and fails a list closed otherwise", () => {
  it("a list holding a Cancelled and a moved visit is read with both facts", async () => {
    const cancelled = visit("2026-10-25T08:00:00Z", "2026-10-25T09:00:00Z", "cancelled");
    const moved = visit("2026-10-25T10:00:00Z", "2026-10-25T11:00:00Z", "planned", undefined, null, true);
    stubVisitApi({ [`GET ${VISITS_URL}`]: { status: 200, body: { items: [cancelled, moved] } } });

    expect(await listVisits()).toEqual({ kind: "listed", visits: [cancelled, moved] });
  });

  it.each([
    ["a state the contract does not name", { state: "decision" }],
    ["Moved written as text", { moved: "true" }],
    ["Moved as null", { moved: null }],
    ["Moved as a number", { moved: 1 }],
  ])("an item with %s makes the list a failure", async (_, broken) => {
    const item = { ...PLANNED, ...broken };
    stubVisitApi({ [`GET ${VISITS_URL}`]: { status: 200, raw: JSON.stringify({ items: [item] }) } });
    expect(await listVisits()).toEqual({ kind: "failed" });
  });

  it("A-F02: an item without `moved` (a backend from before EKO-4-02) is read as not moved", async () => {
    const older: Partial<Visit> = { ...PLANNED };
    delete older.moved;
    stubVisitApi({ [`GET ${VISITS_URL}`]: { status: 200, raw: JSON.stringify({ items: [older] }) } });
    expect(await listVisits()).toEqual({ kind: "listed", visits: [{ ...PLANNED, moved: false }] });
  });
});

describe("K-07: each change goes to its own operation with the wall time as typed", () => {
  it("the edit PUTs the whole visit: the typed date, HH:MM and own address, no offset", async () => {
    const answered = { ...PLANNED, moved: true };
    const { calls } = stubVisitApi({ [`PUT ${EDIT_URL}`]: { status: 200, body: answered } });

    expect(await editVisit(PLANNED.id, change)).toEqual({ kind: "changed", visit: answered });
    expect(calls).toHaveLength(1);
    expect(calls[0]?.body).toStrictEqual({
      start: { date: "2026-10-25", time: "02:30" },
      end: { date: "2026-10-25", time: "03:30" },
      own_address: "Łąkowa 3",
    });
  });

  it("the reschedule POSTs only the start and the end to /reschedule", async () => {
    const answered = { ...PLANNED, moved: true };
    const { calls } = stubVisitApi({ [`POST ${RESCHEDULE_URL}`]: { status: 200, body: answered } });

    expect(await rescheduleVisit(PLANNED.id, times)).toEqual({ kind: "changed", visit: answered });
    expect(calls.map((call) => [call.method, call.url, call.body])).toEqual([
      ["POST", RESCHEDULE_URL, times],
    ]);
  });

  it("the cancel POSTs no body to /cancel", async () => {
    const answered = { ...PLANNED, state: "cancelled" as const };
    const { calls } = stubVisitApi({ [`POST ${CANCEL_URL}`]: { status: 200, body: answered } });

    expect(await cancelVisit(PLANNED.id)).toEqual({ kind: "changed", visit: answered });
    expect(calls.map((call) => [call.method, call.url, call.body])).toEqual([
      ["POST", CANCEL_URL, undefined],
    ]);
  });

  it("an identifier that is not a UUID sends nothing", async () => {
    const { calls } = stubVisitApi({});
    expect(await cancelVisit("../customers")).toEqual({ kind: "notFound" });
    expect(await editVisit("../customers", change)).toEqual({ kind: "notFound" });
    expect(await rescheduleVisit("x", times)).toEqual({ kind: "notFound" });
    expect(calls).toEqual([]);
  });
});

describe("K-07: the answers to a change", () => {
  const answers: [VisitReply, unknown][] = [
    [{ status: 409, body: { detail: "visit held" } }, { kind: "held" }],
    [{ status: 409, body: { detail: "visit cancelled" } }, { kind: "cancelled" }],
    [{ status: 409, body: { detail: "restore it first" } }, { kind: "restoreFirst" }],
    [{ status: 409, body: { detail: "something else" } }, { kind: "failed" }],
    [{ status: 403, body: { detail: "not permitted" } }, { kind: "refused" }],
    [{ status: 404, body: { detail: "not found" } }, { kind: "notFound" }],
    [{ status: 500, body: { detail: "x" } }, { kind: "failed" }],
    [{ status: 200, raw: '{"id":"x"}' }, { kind: "failed" }],
  ];

  it.each(answers)("the edit answered %j is %j", async (reply, expected) => {
    stubVisitApi({ [`PUT ${EDIT_URL}`]: reply });
    expect(await editVisit(PLANNED.id, change)).toEqual(expected);
  });

  it.each(answers)("the cancel answered %j is %j", async (reply, expected) => {
    stubVisitApi({ [`POST ${CANCEL_URL}`]: reply });
    expect(await cancelVisit(PLANNED.id)).toEqual(expected);
  });

  it("a 422 on the reschedule names its DST reasons at their fields", async () => {
    stubVisitApi({
      [`POST ${RESCHEDULE_URL}`]: {
        status: 422,
        body: {
          detail: [
            { type: "nonexistent_local_time", loc: ["body", "start"], msg: "x" },
            { type: "ambiguous_local_time", loc: ["body", "end"], msg: "x" },
          ],
        },
      },
    });
    expect(await rescheduleVisit(PLANNED.id, times)).toEqual({
      kind: "rejected",
      fields: [
        { field: "start", reason: "nonexistent" },
        { field: "end", reason: "ambiguous" },
      ],
    });
  });
});
