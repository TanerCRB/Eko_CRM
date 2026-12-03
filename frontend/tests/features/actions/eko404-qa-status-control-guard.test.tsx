import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  ACTIONS_URL,
  actionList,
  statusUrl,
  stubActionApi,
  writes,
  type ActionReply,
  type ReplySource,
} from "../../support/actions-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-04 K-06 M4, QA: the status control's in-flight guard. A `dblClick` lets React render the
// disabled buttons between the two clicks, so it passes with the guard's ref removed; two clicks
// dispatched in one tick reach the handler before any render, and only the ref drops the second.
// Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const FOLLOW_UPS_PATH = "/zadania";
const DONE_LABEL = "Wykonane";
const CHANGED = "Status zadania zmieniony.";

beforeAll(async () => {
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

async function openFollowUps(shown: Action, routes: Record<string, ReplySource>) {
  const stub = stubActionApi({ [`GET ${ACTIONS_URL}`]: actionList(shown), ...routes });
  window.history.replaceState(null, "", FOLLOW_UPS_PATH);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  const card = await screen.findByRole("article", { name: shown.description });
  return { ...stub, card };
}

describe("K-06 (QA): one status change per pending request, whatever the render timing", () => {
  it("two clicks in one tick send one change while the first is pending", async () => {
    const shown = action({ status: "to_do" });
    const pending = deferred<ActionReply>();
    const { calls, card } = await openFollowUps(shown, {
      [`POST ${statusUrl(shown.id)}`]: () => pending.promise,
    });
    const button = within(card).getByRole("button", { name: DONE_LABEL });

    button.click();
    button.click();

    await vi.waitFor(() => {
      expect(writes(calls)).toHaveLength(1);
    });
    pending.resolve({ status: 200, body: { ...shown, status: "done" } });
    expect(await screen.findByText(CHANGED)).toBeVisible();
    expect(writes(calls)).toHaveLength(1);
  });

  it("contrast: once the first change is answered, a further click sends a second change", async () => {
    const shown = action({ status: "to_do" });
    const { calls, card } = await openFollowUps(shown, {
      [`POST ${statusUrl(shown.id)}`]: { status: 200, body: { ...shown, status: "done" } },
    });

    within(card).getByRole("button", { name: DONE_LABEL }).click();
    expect(await screen.findByText(CHANGED)).toBeVisible();
    const again = await screen.findByRole("article", { name: shown.description });
    within(again).getByRole("button", { name: DONE_LABEL }).click();

    await vi.waitFor(() => {
      expect(writes(calls)).toHaveLength(2);
    });
  });
});
