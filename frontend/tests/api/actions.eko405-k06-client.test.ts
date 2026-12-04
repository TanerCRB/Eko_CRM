import { afterEach, describe, expect, it, vi } from "vitest";
import { readReminders } from "../../src/api/actions";
import { pageNavigation } from "../../src/api/navigation";
import { action } from "../support/actions-http";
import { REMINDERS_URL, reminders, stubAppApi } from "../support/reminders-http";
import { inDeviceZone } from "../support/zone";

// EKO-4-05 K-06, reminders client: GET /api/reminders read as unknown until the count and every
// entry pass the contract; anything outside it fails the whole answer closed, never a partial
// list or a count of its own. Synthetic values only (ADR-0005).
inDeviceZone();

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function raw(body: unknown) {
  return { status: 200 as const, raw: JSON.stringify(body) };
}

describe("K-06: the reminders answer is read as the server gives it", () => {
  it("one GET to /api/reminders with no body, count and entries in the server's order", async () => {
    const first = action({ description: "Pierwsze", due_date: "2026-11-20", overdue: true });
    const second = action({ description: "Drugie", due_date: "2026-12-01" });
    const { calls } = stubAppApi({ [`GET ${REMINDERS_URL}`]: reminders(first, second) });

    expect(await readReminders()).toEqual({ kind: "read", count: 2, actions: [first, second] });
    expect(calls).toEqual([{ method: "GET", url: REMINDERS_URL, body: undefined }]);
  });

  it("nothing due is a read with count 0, not a failure", async () => {
    stubAppApi({ [`GET ${REMINDERS_URL}`]: reminders() });

    expect(await readReminders()).toEqual({ kind: "read", count: 0, actions: [] });
  });

  it("the entries are not reordered by due day or creation", async () => {
    const later = action({ description: "Później", due_date: "2026-12-01", created_at: "2026-11-30T08:00:00Z" });
    const earlier = action({ description: "Wcześniej", due_date: "2026-11-01", created_at: "2026-10-01T08:00:00Z" });
    stubAppApi({ [`GET ${REMINDERS_URL}`]: reminders(later, earlier) });

    expect(await readReminders()).toEqual({ kind: "read", count: 2, actions: [later, earlier] });
  });
});

describe("K-06: an answer outside the contract fails the whole answer closed", () => {
  it.each([
    ["an unknown status", { status: "open" }],
    ["Overdue as a string", { overdue: "true" }],
    ["Overdue missing", { overdue: undefined }],
    ["the manager mark not a boolean", { by_manager: 1 }],
    ["the description missing", { description: undefined }],
    ["a due day that is an instant", { due_date: "2026-12-01T00:00:00Z" }],
  ])("an entry with %s", async (_, change) => {
    stubAppApi({
      [`GET ${REMINDERS_URL}`]: raw({ count: 2, items: [action(), { ...action(), ...change }] }),
    });

    expect(await readReminders()).toEqual({ kind: "failed" });
  });

  it.each([
    ["the count missing", { items: [] }],
    ["the count as text", { count: "1", items: [action()] }],
    ["a negative count", { count: -1, items: [] }],
    ["a fractional count", { count: 1.5, items: [action()] }],
    ["the items missing", { count: 0 }],
    ["the items not a list", { count: 1, items: action() }],
    ["a list, not an object", [action()]],
    ["no body at all", null],
  ])("an answer with %s", async (_, body) => {
    stubAppApi({ [`GET ${REMINDERS_URL}`]: raw(body) });

    expect(await readReminders()).toEqual({ kind: "failed" });
  });

  it("a count that differs from the list is a failure, not one of the two numbers", async () => {
    stubAppApi({ [`GET ${REMINDERS_URL}`]: raw({ count: 3, items: [action(), action()] }) });

    expect(await readReminders()).toEqual({ kind: "failed" });
  });
});

describe("K-06: a refused or failed read is a failure", () => {
  it.each([
    ["500", { status: 500 as const, body: { detail: "error" } }],
    ["503", { status: 503 as const, body: { detail: "temporarily unavailable" } }],
    ["403", { status: 403 as const, body: { detail: "not permitted" } }],
  ])("a %s answer", async (_, reply) => {
    stubAppApi({ [`GET ${REMINDERS_URL}`]: reply });

    expect(await readReminders()).toEqual({ kind: "failed" });
  });

  it("a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))));

    expect(await readReminders()).toEqual({ kind: "failed" });
  });

  it("a 401 is a failure and starts the login like every other read", async () => {
    const assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
    stubAppApi({ [`GET ${REMINDERS_URL}`]: { status: 401, body: { detail: "not authenticated" } } });

    expect(await readReminders()).toEqual({ kind: "failed" });
    expect(assign).toHaveBeenCalledTimes(1);
  });
});
