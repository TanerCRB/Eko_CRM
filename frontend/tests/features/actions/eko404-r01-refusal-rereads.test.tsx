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
  note,
  NOTE_ID,
  noteActionsUrl,
  sequence,
  statusUrl,
  stubActionApi,
  TRANSITION_REFUSED,
  VISIT_ID,
  visit,
  type RecordedCall,
  type ReplySource,
} from "../../support/actions-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-04 Reviewer R-01 (K-06 status control): a status change the server refuses as 409
// `transition not allowed` or 404 `not found` is followed by a re-read, so the card shows the
// stored status and offers only the transitions from it, while the refusal's message stays shown;
// a 404 whose action left the caller's scope removes the card and keeps the message. Device in
// New York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const FOLLOW_UPS_PATH = "/zadania";
const LABEL = { to_do: "Do zrobienia", in_progress: "W toku", done: "Wykonane", cancelled: "Anulowane" };
const TRANSITION_REFUSED_TEXT = "Ta zmiana statusu nie jest dozwolona.";
const NOT_FOUND_TEXT = "Nie znaleziono tego zadania wśród zadań, które możesz czytać.";
const NOT_PERMITTED_TEXT = "Nie możesz wprowadzić tej zmiany statusu.";
const CHANGED = "Status zadania zmieniony.";

beforeAll(async () => {
  await import("../../../src/features/Zadania");
  await import("../../../src/features/Wizyty");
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

function show(path: string, roles: SessionInfo["roles"]) {
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
}

async function openFollowUps(roles: SessionInfo["roles"], routes: Record<string, ReplySource>) {
  const stub = stubActionApi(routes);
  show(FOLLOW_UPS_PATH, roles);
  await screen.findByRole("list", { name: "Zadania" });
  return { ...stub, user: userEvent.setup({ delay: null }) };
}

function offered(card: HTMLElement): string[] {
  const group = within(card).queryByRole("group", { name: "Zmień status" });
  return group === null
    ? []
    : within(group)
        .getAllByRole("button")
        .map((button) => button.textContent);
}

function reads(calls: readonly RecordedCall[], url: string): number {
  return calls.filter((call) => call.method === "GET" && call.url === url).length;
}

describe("R-01: a 409 refusal is followed by a re-read showing the stored status", () => {
  it("the owner's card then shows the stored Done, offers only To do, and keeps the message", async () => {
    const shown = action({ description: "Zamknięte przez kierownika", status: "to_do", overdue: true });
    const stored: Action = { ...shown, status: "done", overdue: false, by_manager: true };
    const { calls, user } = await openFollowUps(["rep"], {
      [`GET ${ACTIONS_URL}`]: sequence(actionList(shown), actionList(stored)),
      [`POST ${statusUrl(shown.id)}`]: TRANSITION_REFUSED,
    });
    const card = screen.getByRole("article", { name: shown.description });

    await user.click(within(card).getByRole("button", { name: LABEL.in_progress }));

    expect(await within(card).findByText(LABEL.done, { selector: ".badge" })).toBeVisible();
    expect(offered(card)).toEqual([LABEL.to_do]);
    expect(within(card).queryByText("Po terminie")).toBeNull();
    expect(within(card).getByText(TRANSITION_REFUSED_TEXT)).toBeVisible();
    expect(screen.getAllByText(TRANSITION_REFUSED_TEXT)).toHaveLength(1);
    expect(reads(calls, ACTIONS_URL)).toBe(2);
    expect(screen.queryByText(CHANGED)).not.toBeInTheDocument();
  });

  it("a `manager`-only session's card on a rep's action then offers nothing and keeps the message", async () => {
    const shown = action({
      description: "Zadanie handlowca",
      status: "to_do",
      owned_by_caller: false,
      authored_by_caller: false,
    });
    const stored: Action = { ...shown, status: "done" };
    const { user } = await openFollowUps(["manager"], {
      [`GET ${ACTIONS_URL}`]: sequence(actionList(shown), actionList(stored)),
      [`POST ${statusUrl(shown.id)}`]: TRANSITION_REFUSED,
    });
    const card = screen.getByRole("article", { name: shown.description });

    await user.click(within(card).getByRole("button", { name: LABEL.cancelled }));

    expect(await within(card).findByText(LABEL.done, { selector: ".badge" })).toBeVisible();
    expect(offered(card)).toEqual([]);
    expect(within(card).getByText(TRANSITION_REFUSED_TEXT)).toBeVisible();
  });

  it("the note view's list is re-read the same way after a 409", async () => {
    const shown = action({ description: "Z notatki", status: "to_do" });
    const stored: Action = { ...shown, status: "cancelled" };
    const stub = stubActionApi({
      [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visit() },
      [`GET /api/visits/${VISIT_ID}/notes`]: { status: 200, body: { items: [note()] } },
      [`GET ${noteActionsUrl(NOTE_ID)}`]: sequence(actionList(shown), actionList(stored)),
      [`POST ${statusUrl(shown.id)}`]: TRANSITION_REFUSED,
    });
    show(`/wizyty/${VISIT_ID}`, ["rep"]);
    const user = userEvent.setup({ delay: null });
    await user.click(await screen.findByRole("button", { name: /^Pokaż zadania z notatki/ }));
    const card = await screen.findByRole("article", { name: shown.description });

    await user.click(within(card).getByRole("button", { name: LABEL.done }));

    expect(await within(card).findByText(LABEL.cancelled, { selector: ".badge" })).toBeVisible();
    expect(offered(card)).toEqual([LABEL.to_do]);
    expect(within(card).getByText(TRANSITION_REFUSED_TEXT)).toBeVisible();
    expect(reads(stub.calls, noteActionsUrl(NOTE_ID))).toBe(2);
  });
});

describe("R-01: a 404 refusal re-reads, the card leaves, the message stays", () => {
  it("the action gone from the caller's scope is no longer listed, and its message is shown once", async () => {
    const gone = action({ description: "Już nie Twoje", status: "to_do" });
    const kept = action({ description: "Zostaje", status: "in_progress" });
    const { calls, user } = await openFollowUps(["rep"], {
      [`GET ${ACTIONS_URL}`]: sequence(actionList(gone, kept), actionList(kept)),
      [`POST ${statusUrl(gone.id)}`]: NOT_FOUND,
    });
    const card = screen.getByRole("article", { name: gone.description });

    await user.click(within(card).getByRole("button", { name: LABEL.done }));

    await vi.waitFor(() => {
      expect(screen.queryByRole("article", { name: gone.description })).toBeNull();
    });
    expect(screen.getByRole("article", { name: kept.description })).toBeVisible();
    expect(screen.getByText(NOT_FOUND_TEXT)).toBeVisible();
    expect(screen.getAllByText(NOT_FOUND_TEXT)).toHaveLength(1);
    expect(reads(calls, ACTIONS_URL)).toBe(2);
  });

  it("the last action gone shows the empty state and the message together", async () => {
    const gone = action({ description: "Jedyne", status: "to_do" });
    const { user } = await openFollowUps(["rep"], {
      [`GET ${ACTIONS_URL}`]: sequence(actionList(gone), actionList()),
      [`POST ${statusUrl(gone.id)}`]: NOT_FOUND,
    });

    await user.click(
      within(screen.getByRole("article", { name: gone.description })).getByRole("button", {
        name: LABEL.done,
      }),
    );

    expect(await screen.findByText("Brak zadań")).toBeVisible();
    expect(screen.getByText(NOT_FOUND_TEXT)).toBeVisible();
  });
});

describe("R-01 contrasts: a success behaves as before; a 403 sends no re-read (A-09)", () => {
  it("an accepted change re-reads, shows the success notice and no refusal message", async () => {
    const shown = action({ description: "Przyjęte", status: "to_do" });
    const moved: Action = { ...shown, status: "in_progress" };
    const { calls, user } = await openFollowUps(["rep"], {
      [`GET ${ACTIONS_URL}`]: sequence(actionList(shown), actionList(moved)),
      [`POST ${statusUrl(shown.id)}`]: { status: 200, body: moved },
    });

    await user.click(
      within(screen.getByRole("article", { name: shown.description })).getByRole("button", {
        name: LABEL.in_progress,
      }),
    );

    expect(await screen.findByText(CHANGED)).toBeVisible();
    await vi.waitFor(() => {
      const card = screen.getByRole("article", { name: shown.description });
      expect(within(card).getByText(LABEL.in_progress, { selector: ".badge" })).toBeVisible();
    });
    expect(screen.queryByText(TRANSITION_REFUSED_TEXT)).not.toBeInTheDocument();
    expect(screen.queryByText(NOT_FOUND_TEXT)).not.toBeInTheDocument();
    expect(reads(calls, ACTIONS_URL)).toBe(2);
  });

  it("a 403 keeps the list as answered, shows its message and reads nothing again", async () => {
    const shown = action({ description: "Bez prawa", status: "to_do" });
    const { calls, user } = await openFollowUps(["rep"], {
      [`GET ${ACTIONS_URL}`]: actionList(shown),
      [`POST ${statusUrl(shown.id)}`]: NOT_PERMITTED,
    });
    const card = screen.getByRole("article", { name: shown.description });

    await user.click(within(card).getByRole("button", { name: LABEL.done }));

    expect(await within(card).findByText(NOT_PERMITTED_TEXT)).toBeVisible();
    expect(reads(calls, ACTIONS_URL)).toBe(1);
  });
});
