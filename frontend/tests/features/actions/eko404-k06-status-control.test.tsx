import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  ACTIONS_URL,
  actionList,
  NOT_FOUND,
  NOT_PERMITTED,
  sequence,
  statusUrl,
  stubActionApi,
  TRANSITION_REFUSED,
  writes,
  type ActionReply,
  type ReplySource,
} from "../../support/actions-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-04 K-06, the status control: it offers only what the server accepts for the session (the
// owner every glossary transition, a `manager`-only session on a rep's action only Done and
// Cancelled from To do or In progress), sends one change per click, and shows each refusal's own
// message. Device in New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const FOLLOW_UPS_PATH = "/zadania";
const LABEL = { to_do: "Do zrobienia", in_progress: "W toku", done: "Wykonane", cancelled: "Anulowane" };
const MESSAGES = {
  changeNotPermitted: "Nie możesz wprowadzić tej zmiany statusu.",
  actionNotFound: "Nie znaleziono tego zadania wśród zadań, które możesz czytać.",
  transitionRefused: "Ta zmiana statusu nie jest dozwolona.",
  changeFailed: "Nie udało się zmienić statusu. Spróbuj ponownie.",
};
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

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

async function openFollowUps(
  shown: Action,
  roles: SessionInfo["roles"],
  routes: Record<string, ReplySource> = {},
) {
  const stub = stubActionApi({ [`GET ${ACTIONS_URL}`]: actionList(shown), ...routes });
  window.history.replaceState(null, "", FOLLOW_UPS_PATH);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
  const card = await screen.findByRole("article", { name: shown.description });
  return { ...stub, card, user: userEvent.setup({ delay: null }) };
}

function offered(card: HTMLElement): string[] {
  const group = within(card).queryByRole("group", { name: "Zmień status" });
  return group === null
    ? []
    : within(group)
        .getAllByRole("button")
        .map((button) => button.textContent);
}

function refusalTexts(): string[] {
  return Object.values(MESSAGES).filter((text) => screen.queryByText(text) !== null);
}

describe("K-06: the owner is offered every glossary transition from the stored status", () => {
  it.each([
    ["to_do", [LABEL.in_progress, LABEL.done, LABEL.cancelled]],
    ["in_progress", [LABEL.done, LABEL.cancelled, LABEL.to_do]],
    ["done", [LABEL.to_do]],
    ["cancelled", [LABEL.to_do]],
  ] as const)("an owned action in %s offers exactly %j", async (status, expected) => {
    const { card } = await openFollowUps(action({ status }), ["rep"]);

    expect([...offered(card)].sort()).toEqual([...expected].sort());
  });

  it("an owner holding `rep` and `manager` is offered the full set on its own action", async () => {
    const { card } = await openFollowUps(action({ status: "to_do" }), ["rep", "manager"]);

    expect([...offered(card)].sort()).toEqual([LABEL.in_progress, LABEL.done, LABEL.cancelled].sort());
  });

  it("the owner is offered the full set on an action the manager created for it (G-3 A)", async () => {
    const { card } = await openFollowUps(
      action({ status: "done", by_manager: true, authored_by_caller: false }),
      ["rep"],
    );

    expect(offered(card)).toEqual([LABEL.to_do]);
  });
});

describe("K-06: a `manager`-only session on a rep's action is offered only Done and Cancelled", () => {
  const repsAction = (status: Action["status"]) =>
    action({ status, owned_by_caller: false, authored_by_caller: false, owner_name: "Rep A" });

  it.each(["to_do", "in_progress"] as const)("from %s: only Done and Cancelled", async (status) => {
    const { card } = await openFollowUps(repsAction(status), ["manager"]);

    expect([...offered(card)].sort()).toEqual([LABEL.done, LABEL.cancelled].sort());
  });

  it.each(["done", "cancelled"] as const)("from %s: nothing", async (status) => {
    const { card } = await openFollowUps(repsAction(status), ["manager"]);

    expect(offered(card)).toEqual([]);
  });

  it("contrast: the same action owned by the session offers In progress from To do", async () => {
    const { card } = await openFollowUps(action({ status: "to_do" }), ["manager"]);

    expect(offered(card)).toContain(LABEL.in_progress);
  });

  it("a `rep` session is offered nothing on an action it does not own", async () => {
    const { card } = await openFollowUps(repsAction("to_do"), ["rep"]);

    expect(offered(card)).toEqual([]);
  });
});

describe("K-06: a change is sent once and the list shows the server's answer", () => {
  it("clicking a transition posts that status, then the list is read again", async () => {
    const shown = action({ status: "to_do", description: "Zadzwonić" });
    const moved: Action = { ...shown, status: "in_progress" };
    const { calls, card, user } = await openFollowUps(shown, ["rep"], {
      [`GET ${ACTIONS_URL}`]: sequence(actionList(shown), actionList(moved)),
      [`POST ${statusUrl(shown.id)}`]: { status: 200, body: moved },
    });

    await user.click(within(card).getByRole("button", { name: LABEL.in_progress }));

    expect(await screen.findByText(CHANGED)).toBeVisible();
    expect(writes(calls)).toEqual([
      { method: "POST", url: statusUrl(shown.id), body: { status: "in_progress" } },
    ]);
    const after = await screen.findByRole("article", { name: "Zadzwonić" });
    expect(within(after).getByText(LABEL.in_progress, { selector: ".badge" })).toBeVisible();
  });

  it("a double click sends one change while the first is pending", async () => {
    const shown = action({ status: "to_do" });
    const pending = deferred<ActionReply>();
    const { calls, card, user } = await openFollowUps(shown, ["rep"], {
      [`POST ${statusUrl(shown.id)}`]: () => pending.promise,
    });

    await user.dblClick(within(card).getByRole("button", { name: LABEL.done }));

    expect(writes(calls)).toHaveLength(1);
    pending.resolve({ status: 200, body: { ...shown, status: "done" } });
    expect(await screen.findByText(CHANGED)).toBeVisible();
    expect(writes(calls)).toHaveLength(1);
  });

  it.each([
    ["403 not permitted", NOT_PERMITTED, MESSAGES.changeNotPermitted],
    ["404 not found", NOT_FOUND, MESSAGES.actionNotFound],
    ["409 transition not allowed", TRANSITION_REFUSED, MESSAGES.transitionRefused],
    ["500", { status: 500 as const, body: { detail: "error" } }, MESSAGES.changeFailed],
  ])("a change answered %s shows its own message and no other", async (_, reply, text) => {
    const shown = action({ status: "to_do" });
    const { card, user } = await openFollowUps(shown, ["rep"], {
      [`POST ${statusUrl(shown.id)}`]: reply,
    });

    await user.click(within(card).getByRole("button", { name: LABEL.done }));

    expect(await within(card).findByText(text)).toBeVisible();
    expect(refusalTexts()).toEqual([text]);
    expect(screen.queryByText(CHANGED)).not.toBeInTheDocument();
  });
});
