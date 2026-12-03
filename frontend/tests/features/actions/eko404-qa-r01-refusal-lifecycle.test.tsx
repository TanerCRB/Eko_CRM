import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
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
  type ActionReply,
  type ReplySource,
} from "../../support/actions-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-04 Reviewer R-01, QA: the lifecycle around the fix. A refusal's message kept above the list
// for an action that left it goes once another change is accepted; and the two kinds of re-read
// stay apart: a retry after a failed read shows loading until answered, while the refresh after a
// 409 keeps the list (and the card's message) shown until answered. Device in New York, every
// answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const FOLLOW_UPS_PATH = "/zadania";
const DONE_LABEL = "Wykonane";
const IN_PROGRESS_LABEL = "W toku";
const NOT_FOUND_TEXT = "Nie znaleziono tego zadania wśród zadań, które możesz czytać.";
const NOT_PERMITTED_TEXT = "Nie możesz wprowadzić tej zmiany statusu.";
const TRANSITION_REFUSED_TEXT = "Ta zmiana statusu nie jest dozwolona.";
const CHANGED = "Status zadania zmieniony.";
const LOAD_FAILED = "Nie udało się wczytać zadań.";
const RETRY = "Spróbuj ponownie";
const LOADING = "Ładowanie…";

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

function openFollowUps(routes: Record<string, ReplySource>) {
  const stub = stubActionApi(routes);
  window.history.replaceState(null, "", FOLLOW_UPS_PATH);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  return { ...stub, user: userEvent.setup({ delay: null }) };
}

// The first read answers `first`; every later read waits for `later`.
function firstThenPending(first: ActionReply, later: Promise<ActionReply>): () => Promise<ActionReply> {
  let served = 0;
  return () => {
    served += 1;
    return served === 1 ? Promise.resolve(first) : later;
  };
}

describe("R-01 (QA): a message kept above the list lasts until another change is accepted", () => {
  const gone = action({ description: "Już nie Twoje", status: "to_do" });
  const kept = action({ description: "Zostaje", status: "to_do" });

  it("an accepted change on another action removes the message of the action that left", async () => {
    const moved: Action = { ...kept, status: "in_progress" };
    const { user } = openFollowUps({
      [`GET ${ACTIONS_URL}`]: sequence(actionList(gone, kept), actionList(kept), actionList(moved)),
      [`POST ${statusUrl(gone.id)}`]: NOT_FOUND,
      [`POST ${statusUrl(kept.id)}`]: { status: 200, body: moved },
    });
    const goneCard = await screen.findByRole("article", { name: gone.description });
    await user.click(within(goneCard).getByRole("button", { name: DONE_LABEL }));
    await vi.waitFor(() => {
      expect(screen.queryByRole("article", { name: gone.description })).toBeNull();
    });
    expect(screen.getByText(NOT_FOUND_TEXT)).toBeVisible();

    const keptCard = screen.getByRole("article", { name: kept.description });
    await user.click(within(keptCard).getByRole("button", { name: IN_PROGRESS_LABEL }));

    expect(await screen.findByText(CHANGED)).toBeVisible();
    await vi.waitFor(() => {
      expect(screen.queryByText(NOT_FOUND_TEXT)).not.toBeInTheDocument();
    });
  });

  it("contrast: a refused change on the other action leaves that message shown", async () => {
    const { user } = openFollowUps({
      [`GET ${ACTIONS_URL}`]: sequence(actionList(gone, kept), actionList(kept)),
      [`POST ${statusUrl(gone.id)}`]: NOT_FOUND,
      [`POST ${statusUrl(kept.id)}`]: NOT_PERMITTED,
    });
    const goneCard = await screen.findByRole("article", { name: gone.description });
    await user.click(within(goneCard).getByRole("button", { name: DONE_LABEL }));
    await vi.waitFor(() => {
      expect(screen.queryByRole("article", { name: gone.description })).toBeNull();
    });

    const keptCard = screen.getByRole("article", { name: kept.description });
    await user.click(within(keptCard).getByRole("button", { name: IN_PROGRESS_LABEL }));

    expect(await within(keptCard).findByText(NOT_PERMITTED_TEXT)).toBeVisible();
    expect(screen.getByText(NOT_FOUND_TEXT)).toBeVisible();
  });
});

describe("R-01 (QA): a retry shows loading, a refresh keeps the list shown", () => {
  it("a retry after a failed read shows loading, not the failure, until it is answered", async () => {
    const shown = action({ description: "Po ponowieniu", status: "to_do" });
    const pending = deferred<ActionReply>();
    const { user } = openFollowUps({
      [`GET ${ACTIONS_URL}`]: firstThenPending(
        { status: 500, body: { detail: "error" } },
        pending.promise,
      ),
    });
    expect(await screen.findByText(LOAD_FAILED)).toBeVisible();

    await user.click(screen.getByRole("button", { name: RETRY }));

    expect(await screen.findByText(LOADING)).toBeVisible();
    expect(screen.queryByText(LOAD_FAILED)).not.toBeInTheDocument();
    pending.resolve(actionList(shown));
    expect(await screen.findByRole("article", { name: shown.description })).toBeVisible();
  });

  it("contrast: the refresh after a 409 keeps the card and its message shown until it is answered", async () => {
    const shown = action({ description: "Odświeżane", status: "to_do" });
    const pending = deferred<ActionReply>();
    const { user } = openFollowUps({
      [`GET ${ACTIONS_URL}`]: firstThenPending(actionList(shown), pending.promise),
      [`POST ${statusUrl(shown.id)}`]: TRANSITION_REFUSED,
    });
    const card = await screen.findByRole("article", { name: shown.description });

    await user.click(within(card).getByRole("button", { name: IN_PROGRESS_LABEL }));

    expect(await within(card).findByText(TRANSITION_REFUSED_TEXT)).toBeVisible();
    expect(screen.getByRole("article", { name: shown.description })).toBe(card);
    expect(screen.queryByText(LOADING)).not.toBeInTheDocument();
    pending.resolve(actionList({ ...shown, status: "done" }));
    await vi.waitFor(() => {
      expect(within(card).getByText(DONE_LABEL, { selector: ".badge" })).toBeVisible();
    });
    expect(within(card).getByText(TRANSITION_REFUSED_TEXT)).toBeVisible();
  });
});
