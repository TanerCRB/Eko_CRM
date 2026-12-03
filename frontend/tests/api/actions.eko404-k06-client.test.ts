import { afterEach, describe, expect, it, vi } from "vitest";
import {
  changeActionStatus,
  createAction,
  listActions,
  listNoteActions,
  readActionHistory,
} from "../../src/api/actions";
import {
  action,
  ACTIONS_URL,
  actionList,
  change,
  history,
  historyUrl,
  NOT_FOUND,
  NOT_PERMITTED,
  NOTE_ID,
  noteActionsUrl,
  OTHER_NOTE_ID,
  rejectedAt,
  statusUrl,
  stubActionApi,
  TRANSITION_REFUSED,
} from "../support/actions-http";
import { inDeviceZone } from "../support/zone";

// EKO-4-04 K-06, the actions client: answers pass the contract or the whole list fails closed
// (an unknown status, a non-boolean Overdue, a due day that is not a calendar date); a create and
// a status change send only their contract body; each refusal is told apart by its status, and a
// 409 is a refused transition only with its exact detail. Synthetic values only (ADR-0005).
inDeviceZone();

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function rawList(item: Record<string, unknown>) {
  return { status: 200 as const, raw: JSON.stringify({ items: [action(), item] }) };
}

describe("K-06: a list is read in the server's order and fails closed outside the contract", () => {
  it("the session's list is read from GET /api/actions, in the order answered", async () => {
    const first = action({ description: "Pierwsze" });
    const second = action({ description: "Drugie", overdue: true, due_date: "2026-11-01" });
    stubActionApi({ [`GET ${ACTIONS_URL}`]: actionList(first, second) });

    expect(await listActions()).toEqual({ kind: "listed", actions: [first, second] });
  });

  it.each([
    ["an unknown status", { status: "open" }],
    ["a status in the prototype's spelling", { status: "todo" }],
    ["Overdue as a string", { overdue: "true" }],
    ["Overdue as null", { overdue: null }],
    ["Overdue missing", { overdue: undefined }],
    ["a due day with a time", { due_date: "2026-12-01T00:00:00" }],
    ["a due day that does not exist", { due_date: "2026-02-30" }],
    ["a manager mark that is not a boolean", { by_manager: 1 }],
    ["an owner flag that is not a boolean", { owned_by_caller: "yes" }],
    ["a description that is not text", { description: 7 }],
    ["an owner name that is not text or null", { owner_name: 3 }],
    ["a creation time that is not an instant", { created_at: "2026-11-20" }],
  ])("a list holding an item with %s is a failure, not a partial list", async (_, change) => {
    stubActionApi({ [`GET ${ACTIONS_URL}`]: rawList({ ...action(), ...change }) });

    expect(await listActions()).toEqual({ kind: "failed" });
  });

  it("contrast: the same list with every value in the contract is listed", async () => {
    const valid = action({ status: "cancelled", overdue: false, due_date: "2028-02-29" });
    stubActionApi({ [`GET ${ACTIONS_URL}`]: rawList({ ...valid }) });

    const result = await listActions();
    expect(result.kind).toBe("listed");
  });

  it("a note's list is read from its own path, and an action of another note fails it", async () => {
    stubActionApi({
      [`GET ${noteActionsUrl(NOTE_ID)}`]: actionList(action(), action({ note_id: OTHER_NOTE_ID })),
    });

    expect(await listNoteActions(NOTE_ID)).toEqual({ kind: "failed" });
  });

  it("a note outside the caller's scope answers not found", async () => {
    stubActionApi({ [`GET ${noteActionsUrl(NOTE_ID)}`]: NOT_FOUND });

    expect(await listNoteActions(NOTE_ID)).toEqual({ kind: "notFound" });
  });

  it("a malformed note identifier is not found and sends no request", async () => {
    const { calls } = stubActionApi({});

    expect(await listNoteActions("../customers")).toEqual({ kind: "notFound" });
    expect(calls).toEqual([]);
  });
});

describe("K-06: a create sends one contract body and tells each refusal apart", () => {
  it("posts the note, the description and the due day exactly as given", async () => {
    const created = action({ due_date: "2026-12-01" });
    const { calls } = stubActionApi({ [`POST ${ACTIONS_URL}`]: { status: 201, body: created } });

    const result = await createAction({
      note_id: NOTE_ID,
      description: "  Opis  ",
      due_date: "2026-12-01",
    });

    expect(result).toEqual({ kind: "created", action: created });
    expect(calls).toEqual([
      {
        method: "POST",
        url: ACTIONS_URL,
        body: { note_id: NOTE_ID, description: "  Opis  ", due_date: "2026-12-01" },
      },
    ]);
  });

  it("a create with no due day sends no due-day key", async () => {
    const { calls } = stubActionApi({ [`POST ${ACTIONS_URL}`]: { status: 201, body: action() } });

    await createAction({ note_id: NOTE_ID, description: "Opis" });

    expect(calls[0]?.body).toEqual({ note_id: NOTE_ID, description: "Opis" });
  });

  it.each([
    ["description", "description"],
    ["due_date", "dueDate"],
    ["note_id", "request"],
  ])("a 422 at %s is a rejection naming that field", async (field, named) => {
    stubActionApi({ [`POST ${ACTIONS_URL}`]: rejectedAt(field) });

    expect(await createAction({ note_id: NOTE_ID, description: "x" })).toEqual({
      kind: "rejected",
      fields: [named],
    });
  });

  it.each([
    ["403", NOT_PERMITTED, "notPermitted"],
    ["404", NOT_FOUND, "notFound"],
    ["500", { status: 500 as const, body: { detail: "error" } }, "failed"],
  ])("a create answered %s is %s", async (_, reply, kind) => {
    stubActionApi({ [`POST ${ACTIONS_URL}`]: reply });

    expect(await createAction({ note_id: NOTE_ID, description: "x" })).toEqual({ kind });
  });

  it("a created answer outside the contract is a failure", async () => {
    stubActionApi({
      [`POST ${ACTIONS_URL}`]: { status: 201, raw: JSON.stringify({ ...action(), status: "new" }) },
    });

    expect(await createAction({ note_id: NOTE_ID, description: "x" })).toEqual({ kind: "failed" });
  });
});

describe("K-06: a status change sends only the status and tells each refusal apart", () => {
  const target = action();

  it("posts the target status to the action's status path", async () => {
    const moved = { ...target, status: "done" as const };
    const { calls } = stubActionApi({ [`POST ${statusUrl(target.id)}`]: { status: 200, body: moved } });

    expect(await changeActionStatus(target.id, "done")).toEqual({ kind: "changed", action: moved });
    expect(calls).toEqual([{ method: "POST", url: statusUrl(target.id), body: { status: "done" } }]);
  });

  it.each([
    ["403 not permitted", NOT_PERMITTED, "notPermitted"],
    ["404 not found", NOT_FOUND, "notFound"],
    ["409 transition not allowed", TRANSITION_REFUSED, "transitionRefused"],
    ["409 with another detail", { status: 409 as const, body: { detail: "other" } }, "failed"],
    ["500", { status: 500 as const, body: { detail: "error" } }, "failed"],
  ])("a change answered %s is %s", async (_, reply, kind) => {
    stubActionApi({ [`POST ${statusUrl(target.id)}`]: reply });

    expect(await changeActionStatus(target.id, "in_progress")).toEqual({ kind });
  });
});

describe("K-06: the history is read oldest first and fails closed outside the contract", () => {
  const target = action();

  it("reads the changes in the order answered", async () => {
    const rows = [change(), change({ from_status: "in_progress", to_status: "done", by_manager: true })];
    stubActionApi({ [`GET ${historyUrl(target.id)}`]: history(...rows) });

    expect(await readActionHistory(target.id)).toEqual({ kind: "read", changes: rows });
  });

  it("a change with an unknown status fails the whole history", async () => {
    stubActionApi({
      [`GET ${historyUrl(target.id)}`]: {
        status: 200,
        raw: JSON.stringify({ items: [change(), { ...change(), to_status: "closed" }] }),
      },
    });

    expect(await readActionHistory(target.id)).toEqual({ kind: "failed" });
  });
});
