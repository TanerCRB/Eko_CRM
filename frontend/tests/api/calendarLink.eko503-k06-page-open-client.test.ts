import { afterEach, describe, expect, it, vi } from "vitest";
import { readLinkStatus, requestCalendarRead } from "../../src/api/calendarLink";
import {
  LINK_READ_URL,
  LINK_URL,
  problem,
  stubCalendarApp,
  type CalendarReply,
} from "../support/calendar-link-http";

// EKO-5-03 K-06, the typed client of the page-open read (draft addendum section 6): the request
// is a POST of the empty object to `/api/calendar-link/read`, answered `{"started": bool}`; the
// link-status read carries `last_read_at`, absent until the first completed read since linking.
// Any refusal or answer outside the contract is a failure, never a started read.

afterEach(() => {
  vi.unstubAllGlobals();
});

const READ_AT = "2026-12-03T11:58:00Z";

describe("K-06: the page-open request", () => {
  it.each([true, false])("posts exactly {} and reads started=%s", async (started) => {
    const { calls } = stubCalendarApp({
      [`POST ${LINK_READ_URL}`]: { status: 200, body: { started } },
    });

    expect(await requestCalendarRead()).toEqual({ kind: "answered", started });
    expect(calls.map(({ method, url, body }) => ({ method, url, body }))).toEqual([
      { method: "POST", url: LINK_READ_URL, body: {} },
    ]);
  });

  it.each<[string, CalendarReply]>([
    ["a 403 for a session without rep", problem(403, "not permitted")],
    ["a 422", problem(422, "unknown field")],
    ["a 500", problem(500, "error")],
    ["a 503", problem(503, "temporarily unavailable")],
    ["a dropped connection", "network-error"],
    ["started as text", { status: 200, raw: JSON.stringify({ started: "true" }) }],
    ["no started", { status: 200, raw: JSON.stringify({}) }],
    ["a list", { status: 200, raw: JSON.stringify([true]) }],
  ])("%s is a failure", async (_, reply) => {
    stubCalendarApp({ [`POST ${LINK_READ_URL}`]: reply });
    expect(await requestCalendarRead()).toEqual({ kind: "failed" });
  });
});

describe("K-06: the link-status read carries the last completed read", () => {
  it("reads last_read_at when it is present", async () => {
    stubCalendarApp({
      [`GET ${LINK_URL}`]: { status: 200, body: { status: "linked", last_read_at: READ_AT } },
    });
    expect(await readLinkStatus()).toEqual({ kind: "read", status: "linked", lastReadAt: READ_AT });
  });

  it("reads none when it is absent (no completed read since linking)", async () => {
    stubCalendarApp({ [`GET ${LINK_URL}`]: { status: 200, body: { status: "linked" } } });
    expect(await readLinkStatus()).toEqual({ kind: "read", status: "linked", lastReadAt: null });
  });

  // The document declares the field optional and nullable; the server omits it, but null is inside
  // the contract and means the same.
  it("reads none when it is null", async () => {
    stubCalendarApp({
      [`GET ${LINK_URL}`]: { status: 200, body: { status: "linked", last_read_at: null } },
    });
    expect(await readLinkStatus()).toEqual({ kind: "read", status: "linked", lastReadAt: null });
  });

  it.each([
    ["an empty string", ""],
    ["a date without a time", "2026-12-03"],
    ["an instant without an offset", "2026-12-03T11:58:00"],
    ["a number", 1764763080],
  ])("a last_read_at that is %s is outside the contract: a failure", async (_, value) => {
    stubCalendarApp({
      [`GET ${LINK_URL}`]: {
        status: 200,
        raw: JSON.stringify({ status: "linked", last_read_at: value }),
      },
    });
    expect(await readLinkStatus()).toEqual({ kind: "failed" });
  });
});
