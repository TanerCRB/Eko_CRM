import { afterEach, describe, expect, it, vi } from "vitest";
import { readLinkStatus, requestCalendarRead } from "../../src/api/calendarLink";
import {
  LINK_READ_URL,
  LINK_URL,
  problem,
  stubCalendarApp,
  type CalendarReply,
} from "../support/calendar-link-http";
import type { CalendarRead } from "../../src/api/calendarLink";

// EKO-5-03 K-06, the typed client of the page-open read (draft addendum section 6): the request
// is a POST of the empty object to `/api/calendar-link/read`, answered `{"started": bool}` with
// `requested_at`, the instant of the read to wait for (R-02), left out when no read is awaited;
// the link-status read carries `last_read_at`, absent until the first completed read since
// linking. Any refusal or answer outside the contract is a failure, never a started read.

afterEach(() => {
  vi.unstubAllGlobals();
});

const READ_AT = "2026-12-03T11:58:00Z";

const REQUESTED_AT = "2026-12-03T12:00:00.250Z";

describe("K-06: the page-open request", () => {
  it.each<[string, CalendarRead, { started: boolean; requestedAt: string | null }]>([
    ["a read started at requested_at", { started: true, requested_at: REQUESTED_AT }, { started: true, requestedAt: REQUESTED_AT }],
    [
      "the owner's standing read of requested_at (inside the 30 s)",
      { started: false, requested_at: REQUESTED_AT },
      { started: false, requestedAt: REQUESTED_AT },
    ],
    ["no read to wait for (no working link)", { started: false }, { started: false, requestedAt: null }],
  ])("posts exactly {} and reads %s", async (_, body, expected) => {
    const { calls } = stubCalendarApp({
      [`POST ${LINK_READ_URL}`]: { status: 200, body },
    });

    expect(await requestCalendarRead()).toEqual({ kind: "answered", ...expected });
    expect(calls.map(({ method, url, body: sent }) => ({ method, url, body: sent }))).toEqual([
      { method: "POST", url: LINK_READ_URL, body: {} },
    ]);
  });

  // The document declares `requested_at` optional and nullable; the server omits it, but null is
  // inside the contract and means the same.
  it("a null requested_at is no read to wait for", async () => {
    stubCalendarApp({
      [`POST ${LINK_READ_URL}`]: { status: 200, raw: JSON.stringify({ started: false, requested_at: null }) },
    });
    expect(await requestCalendarRead()).toEqual({ kind: "answered", started: false, requestedAt: null });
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
    // Assumption A-07: a started read with no instant leaves nothing to wait for.
    ["a started read without requested_at", { status: 200, raw: JSON.stringify({ started: true }) }],
    ["requested_at as an empty string", { status: 200, raw: JSON.stringify({ started: true, requested_at: "" }) }],
    [
      "requested_at as a date without a time",
      { status: 200, raw: JSON.stringify({ started: true, requested_at: "2026-12-03" }) },
    ],
    [
      "requested_at without an offset",
      { status: 200, raw: JSON.stringify({ started: true, requested_at: "2026-12-03T12:00:00" }) },
    ],
    ["requested_at as a number", { status: 200, raw: JSON.stringify({ started: true, requested_at: 1764763 }) }],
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
    // A number, not epoch seconds: a 10-digit literal reads as a NIP to the K-07 guard.
    ["a number", 1764763],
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
