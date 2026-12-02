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
  change,
  history,
  historyUrl,
  stubActionApi,
  type ReplySource,
} from "../../support/actions-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-04 K-06, the Follow-ups screen (G-12 A): the session's actions in the server's order with
// status, owner, the due day through warsaw.ts and the Overdue mark only where the server's flag
// is true; the manager mark on manager-created actions and manager-made history rows, taken from
// the answer and never from the session; markup in a description shown as text. Device in New
// York, every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const FOLLOW_UPS_PATH = "/zadania";
const OVERDUE = "Po terminie";
const MANAGER = "Kierownik";

beforeAll(async () => {
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

function show(roles: SessionInfo["roles"], path = FOLLOW_UPS_PATH) {
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
}

async function openFollowUps(
  items: Action[],
  roles: SessionInfo["roles"] = ["rep"],
  routes: Record<string, ReplySource> = {},
) {
  const stub = stubActionApi({ [`GET ${ACTIONS_URL}`]: actionList(...items), ...routes });
  show(roles);
  await screen.findByRole("list", { name: "Zadania" });
  return { ...stub, user: userEvent.setup({ delay: null }) };
}

function card(description: string): HTMLElement {
  return screen.getByRole("article", { name: description });
}

describe("K-06: the Follow-ups screen is reached and lists the session's actions", () => {
  it("the dashboard links to it, and it reads GET /api/actions once", async () => {
    const { calls } = stubActionApi({ [`GET ${ACTIONS_URL}`]: actionList(action()) });
    show(["rep"], "/");
    const user = userEvent.setup({ delay: null });

    await user.click(screen.getByRole("link", { name: "Zadania" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Zadania" })).toBeVisible();
    await screen.findByRole("list", { name: "Zadania" });
    expect(window.location.pathname).toBe(FOLLOW_UPS_PATH);
    expect(calls.map((call) => `${call.method} ${call.url}`)).toEqual([`GET ${ACTIONS_URL}`]);
  });

  it("the actions are listed in the server's order, each with its status and owner", async () => {
    await openFollowUps([
      action({ description: "Pierwsze", status: "in_progress", owner_name: "Rep Bartek" }),
      action({ description: "Drugie", status: "cancelled", owner_name: "Rep Alicja" }),
    ], ["manager"]);

    const list = screen.getByRole("list", { name: "Zadania" });
    const cards = within(list).getAllByRole("article");
    expect(cards.map((item) => item.querySelector("h3")?.textContent)).toEqual([
      "Pierwsze",
      "Drugie",
    ]);
    expect(within(card("Pierwsze")).getByText("W toku", { selector: ".badge" })).toBeVisible();
    expect(within(card("Pierwsze")).getByText("Opiekun: Rep Bartek")).toBeVisible();
    expect(within(card("Drugie")).getByText("Anulowane", { selector: ".badge" })).toBeVisible();
    expect(within(card("Drugie")).getByText("Opiekun: Rep Alicja")).toBeVisible();
  });

  it("an owner with no display name is shown with the fixed fallback", async () => {
    await openFollowUps([action({ description: "Bez nazwy", owner_name: null })]);

    expect(within(card("Bez nazwy")).getByText("Opiekun: Nieznana osoba")).toBeVisible();
  });

  it("no action shows the empty state", async () => {
    stubActionApi({ [`GET ${ACTIONS_URL}`]: actionList() });
    show(["rep"]);

    expect(await screen.findByText("Brak zadań")).toBeVisible();
    expect(screen.queryByRole("list", { name: "Zadania" })).toBeNull();
  });

  it("a failed read is shown as a failure with a retry, not as an empty list", async () => {
    stubActionApi({ [`GET ${ACTIONS_URL}`]: { status: 500, body: { detail: "error" } } });
    show(["rep"]);

    expect(await screen.findByText("Nie udało się wczytać zadań.")).toBeVisible();
    expect(screen.getByRole("button", { name: "Spróbuj ponownie" })).toBeVisible();
    expect(screen.queryByText("Brak zadań")).not.toBeInTheDocument();
  });

  it("an answer outside the contract is shown as a failure, not as a partial list", async () => {
    stubActionApi({
      [`GET ${ACTIONS_URL}`]: {
        status: 200,
        raw: JSON.stringify({ items: [action({ description: "Dobre" }), { ...action(), overdue: "yes" }] }),
      },
    });
    show(["rep"]);

    expect(await screen.findByText("Nie udało się wczytać zadań.")).toBeVisible();
    expect(screen.queryByText("Dobre")).not.toBeInTheDocument();
  });
});

describe("K-06: the due day is the server's Warsaw day, shown through warsaw.ts", () => {
  it("2026-12-01 shows 1 December, not 30 November, on a device in New York", async () => {
    await openFollowUps([action({ description: "Na grudzień", due_date: "2026-12-01" })]);

    expect(within(card("Na grudzień")).getByText("Termin: 1 grudnia 2026")).toBeVisible();
    expect(screen.queryByText(/30 listopada/)).not.toBeInTheDocument();
  });

  it("an action with no due day says so", async () => {
    await openFollowUps([action({ description: "Kiedyś", due_date: null })]);

    expect(within(card("Kiedyś")).getByText("Bez terminu")).toBeVisible();
  });
});

describe("K-06: the Overdue mark follows only the server's flag", () => {
  it("contrast: two actions with the same past due day, only the one flagged Overdue is marked", async () => {
    clockAt("2026-12-20T12:00:00Z");
    await openFollowUps([
      action({ description: "Flagowane", due_date: "2026-12-01", overdue: true }),
      action({ description: "Nieflagowane", due_date: "2026-12-01", overdue: false }),
    ]);

    expect(within(card("Flagowane")).getByText(OVERDUE)).toBeVisible();
    expect(within(card("Nieflagowane")).queryByText(OVERDUE)).toBeNull();
  });

  it("a future due day flagged Overdue by the server is marked; the browser does not overrule it", async () => {
    clockAt("2026-11-01T12:00:00Z");
    await openFollowUps([action({ description: "Przyszłe", due_date: "2027-01-15", overdue: true })]);

    expect(within(card("Przyszłe")).getByText(OVERDUE)).toBeVisible();
  });
});

describe("K-06: the manager mark comes from the answer, never from the session", () => {
  it("a manager-created action carries the mark; contrast: a rep-created one does not", async () => {
    await openFollowUps([
      action({ description: "Od kierownika", by_manager: true, author_name: "Maria Kierowniczka" }),
      action({ description: "Własne", by_manager: false }),
    ]);

    expect(within(card("Od kierownika")).getByText(MANAGER)).toBeVisible();
    expect(within(card("Od kierownika")).getByText("Autor: Maria Kierowniczka")).toBeVisible();
    expect(within(card("Własne")).queryByText(MANAGER)).toBeNull();
  });

  it("a `manager` session sees no mark on an action the answer does not mark", async () => {
    await openFollowUps(
      [action({ description: "Rep utworzył", by_manager: false, owned_by_caller: false })],
      ["manager"],
    );

    expect(within(card("Rep utworzył")).queryByText(MANAGER)).toBeNull();
  });

  it("a manager-made history row carries the mark; contrast: the rep's row does not", async () => {
    const shown = action({ description: "Z historią", status: "done" });
    const { user } = await openFollowUps([shown], ["rep"], {
      [`GET ${historyUrl(shown.id)}`]: history(
        change({ from_status: "to_do", to_status: "in_progress", changer_name: "Anna Testowa" }),
        change({
          from_status: "in_progress",
          to_status: "done",
          changer_name: "Maria Kierowniczka",
          by_manager: true,
          changed_by_caller: false,
          changed_at: "2026-11-22T23:30:00Z",
        }),
      ),
    });

    await user.click(within(card("Z historią")).getByRole("button", { name: "Pokaż historię statusu" }));

    const rows = within(await screen.findByRole("list", { name: "Historia statusu" })).getAllByRole(
      "listitem",
    );
    expect(rows).toHaveLength(2);
    const [first, second] = rows as [HTMLElement, HTMLElement];
    expect(first).toHaveTextContent("Do zrobienia → W toku");
    expect(first).toHaveTextContent("Anna Testowa");
    expect(within(first).queryByText(MANAGER)).toBeNull();
    expect(second).toHaveTextContent("W toku → Wykonane");
    expect(second).toHaveTextContent("Maria Kierowniczka");
    expect(within(second).getByText(MANAGER)).toBeVisible();
    // 23:30Z on 22 November is already 23 November in Warsaw, and still 22 November in New York.
    expect(second).toHaveTextContent("23 listopada 2026, 00:30");
  });

  it("an action never moved shows that its history is empty", async () => {
    const shown = action({ description: "Nowe" });
    const { user } = await openFollowUps([shown], ["rep"], {
      [`GET ${historyUrl(shown.id)}`]: history(),
    });

    await user.click(within(card("Nowe")).getByRole("button", { name: "Pokaż historię statusu" }));

    expect(await screen.findByText("Status nie był jeszcze zmieniany.")).toBeVisible();
  });
});

describe("K-06: a description is text, and stays out of the location and storage", () => {
  it("markup in a description is shown as typed, never interpreted", async () => {
    const markup = '<img src=x onerror="alert(1)"><b>pogrubione</b> &amp;';
    await openFollowUps([action({ description: markup })]);

    expect(screen.getByRole("heading", { level: 3, name: markup })).toBeVisible();
    expect(document.querySelector("img[src='x']")).toBeNull();
    expect(document.querySelector("b")).toBeNull();
  });

  it("after the list is shown, neither the location nor storage holds a description", async () => {
    await openFollowUps([action({ description: "Poufny opis 2718" })]);

    const stored = [window.localStorage, window.sessionStorage].flatMap((storage) =>
      Array.from({ length: storage.length }, (_, index) => {
        const key = storage.key(index) ?? "";
        return `${key}=${storage.getItem(key) ?? ""}`;
      }),
    );
    for (const place of [window.location.href, JSON.stringify(window.history.state), ...stored]) {
      expect(place).not.toContain("Poufny");
    }
  });
});
