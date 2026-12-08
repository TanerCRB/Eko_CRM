import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { action, statusUrl } from "../../support/actions-http";
import {
  ACTIONS_URL,
  deferredReply,
  FROZEN_NOW,
  inOrder,
  pageData,
  REMINDERS_URL,
  session,
  stubCalendarApp,
  type CalendarReply,
  type CalendarSource,
  type SentRequest,
} from "../../support/calendar-link-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 K-05: My day's second column shows exactly the entries the one reminders read returns
// (owned or authored, EKO-4-05 G-1 A), the same entries as the Pulpit list, in the server's order,
// each with the server's Overdue mark, with the reminders' empty and load-error states and a
// "Wszystkie zadania" link to /zadania. No number of its own (G-4 A). The providers stand as in
// mount.tsx, outside StrictMode so every read counts once. Synthetic values only (ADR-0005).
inDeviceZone();

const COLUMN = "Sprawy do załatwienia";
const AREA = "Przypomnienia";
const OVERDUE = "Po terminie";
const NOTHING_DUE = "Nic nie czeka na dziś";
const LOAD_FAILED = "Nie udało się wczytać przypomnień.";
const MINUTE = 60_000;

let assign: MockInstance<(url: string) => void>;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// Not in due-day order, so a re-sort by due day would show.
const A = action({ description: "Zaległe A", due_date: "2026-11-20", overdue: true });
const B = action({ description: "Dzisiejsze B", due_date: "2026-12-03" });
const C = action({
  description: "Od kierownika C",
  due_date: "2026-12-01",
  by_manager: true,
  author_name: "Marek Kierownik",
  owned_by_caller: true,
  authored_by_caller: false,
});
const D = action({ description: "Wcześniejsze D", due_date: "2026-11-30" });

function answer(...items: Action[]): CalendarReply {
  return { status: 200, body: { count: items.length, items } };
}

function open(
  path: string,
  reminders: CalendarSource,
  { roles = ["rep"], routes = {} }: { roles?: SessionInfo["roles"]; routes?: Record<string, CalendarSource> } = {},
) {
  const stub = stubCalendarApp({ ...pageData(), [`GET ${REMINDERS_URL}`]: reminders, ...routes });
  clockAt(FROZEN_NOW);
  window.history.replaceState(null, "", path);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  render(
    <SessionContext value={session(roles)}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  return { ...stub, user };
}

function reads(calls: readonly SentRequest[]): number {
  return calls.filter((call) => call.method === "GET" && call.url === REMINDERS_URL).length;
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 120));
  });
}

async function column(): Promise<HTMLElement> {
  return screen.findByRole("region", { name: COLUMN });
}

// Each entry's name is its description heading (ActionCard's aria-labelledby).
function namesIn(articles: readonly HTMLElement[]): string[] {
  return articles.map((article) => {
    const id = article.getAttribute("aria-labelledby");
    return id === null ? "" : (document.getElementById(id)?.textContent ?? "");
  });
}

async function columnEntries(): Promise<string[]> {
  const region = await column();
  return namesIn(await within(region).findAllByRole("article"));
}

function navigationLink(name: string): HTMLElement {
  const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation).getByRole("link", { name });
}

describe("K-05: the column shows the one read's answer as given", () => {
  it("the column shows [A, B, C, D] in the server's order, Overdue on A only, and the Pulpit list is the same, from one read", async () => {
    const { calls, user } = open("/moj-dzien", answer(A, B, C, D));

    expect(await columnEntries()).toEqual(["Zaległe A", "Dzisiejsze B", "Od kierownika C", "Wcześniejsze D"]);
    const region = await column();
    expect(within(within(region).getByRole("article", { name: "Zaległe A" })).getByText(OVERDUE)).toBeVisible();
    for (const name of ["Dzisiejsze B", "Od kierownika C", "Wcześniejsze D"]) {
      expect(within(within(region).getByRole("article", { name })).queryByText(OVERDUE)).toBeNull();
    }
    expect(within(within(region).getByRole("article", { name: "Od kierownika C" })).getByText("Kierownik")).toBeVisible();
    expect(reads(calls)).toBe(1);

    await user.click(navigationLink("Pulpit"));
    const area = await screen.findByRole("region", { name: AREA });
    expect(namesIn(within(area).getAllByRole("article"))).toEqual([
      "Zaległe A",
      "Dzisiejsze B",
      "Od kierownika C",
      "Wcześniejsze D",
    ]);
    await settle();
    expect(reads(calls)).toBe(1);
  });

  it("G-4 A: the column shows no number of its own", async () => {
    open("/moj-dzien", answer(A, B, C, D));
    const region = await column();
    await within(region).findAllByRole("article");

    expect(within(region).queryByText(/^\s*\d+\s*$/)).toBeNull();
    expect(within(region).queryByText(/Otwarte/)).toBeNull();
  });

  it("the link is 'Wszystkie zadania' to /zadania; an ordinary click lands there in-app and reads no reminders", async () => {
    const { calls, user } = open("/moj-dzien", answer(A));
    const region = await column();
    await within(region).findAllByRole("article");
    const link = within(region).getByRole("link", { name: "Wszystkie zadania" });

    expect(link).toHaveAttribute("href", "/zadania");
    await user.click(link);

    expect(window.location.pathname).toBe("/zadania");
    expect(await screen.findByRole("heading", { level: 1, name: "Zadania" })).toBeVisible();
    expect(assign).not.toHaveBeenCalled();
    await settle();
    expect(reads(calls)).toBe(1);
  });
});

describe("K-05: contrasts", () => {
  it("(i) after an accepted status change on /zadania the re-read drops A, and the column shows [B, C, D] with two reads", async () => {
    const { calls, user } = open("/moj-dzien", inOrder(answer(A, B, C, D), answer(B, C, D)), {
      routes: {
        [`GET ${ACTIONS_URL}`]: { status: 200, body: { items: [A] } },
        [`POST ${statusUrl(A.id)}`]: { status: 200, body: { ...A, status: "done", overdue: false } },
      },
    });
    await columnEntries();

    await user.click(within(await column()).getByRole("link", { name: "Wszystkie zadania" }));
    const card = await screen.findByRole("article", { name: "Zaległe A" });
    await user.click(within(card).getByRole("button", { name: "Wykonane" }));
    await screen.findByText("Status zadania zmieniony.");
    await settle();
    await user.click(navigationLink("Mój dzień"));

    await vi.waitFor(async () => {
      expect(await columnEntries()).toEqual(["Dzisiejsze B", "Od kierownika C", "Wcześniejsze D"]);
    });
    expect(reads(calls)).toBe(2);
  });

  it("(ii) an entry the read returns with a future due day is shown: the column filters nothing", async () => {
    const future = action({ description: "Przyszłe E", due_date: "2026-12-20" });
    open("/moj-dzien", answer(future, B));

    expect(await columnEntries()).toEqual(["Przyszłe E", "Dzisiejsze B"]);
  });

  it("(iii) a past due day with overdue false from the server shows no Overdue mark", async () => {
    const notMarked = { ...B, due_date: "2026-11-01", overdue: false };
    open("/moj-dzien", answer(notMarked));
    const region = await column();
    const card = await within(region).findByRole("article", { name: "Dzisiejsze B" });

    expect(within(card).queryByText(OVERDUE)).toBeNull();
  });

  it("(iv) an empty answer shows the reminders' empty state, not a blank column", async () => {
    open("/moj-dzien", answer());
    const region = await column();

    expect(await within(region).findByText(NOTHING_DUE)).toBeVisible();
    expect(within(region).queryByText(LOAD_FAILED)).toBeNull();
    expect(within(region).queryAllByRole("article")).toEqual([]);
  });

  it.each([
    ["a 503", { status: 503, body: { detail: "x" } }],
    ["a network failure", "network-error"],
  ] satisfies [string, CalendarReply][])("(iv) %s shows the load error, not the empty state", async (_, failure) => {
    open("/moj-dzien", failure);
    const region = await column();

    expect(await within(region).findByText(LOAD_FAILED)).toBeVisible();
    expect(within(region).getByRole("alert")).toHaveTextContent(LOAD_FAILED);
    expect(within(region).queryByText(NOTHING_DUE)).toBeNull();
    expect(within(region).queryAllByRole("article")).toEqual([]);
  });
});

describe("K-05: edges", () => {
  it("loading: while the read is pending the column shows neither the empty state nor entries", async () => {
    const pending = deferredReply();
    open("/moj-dzien", () => pending.promise);
    const region = await column();

    expect(within(region).getByRole("status")).toHaveTextContent("Ładowanie…");
    expect(within(region).queryByText(NOTHING_DUE)).toBeNull();
    expect(within(region).queryAllByRole("article")).toEqual([]);

    await act(async () => {
      pending.resolve(answer(B));
      await pending.promise;
    });
    expect(await columnEntries()).toEqual(["Dzisiejsze B"]);
  });

  it("the limit: 101 entries are all shown, no cap", async () => {
    const many = Array.from({ length: 101 }, (_, index) =>
      action({ description: `Zadanie ${String(index + 1).padStart(3, "0")}`, due_date: "2026-12-01" }),
    );
    open("/moj-dzien", answer(...many));

    const shown = await columnEntries();
    expect(shown).toHaveLength(101);
    expect(shown[0]).toBe("Zadanie 001");
    expect(shown[100]).toBe("Zadanie 101");
  });

  it("one entry, and two entries with identical descriptions are both shown", async () => {
    const twin = action({ description: "Bliźniak", due_date: "2026-12-01" });
    const other = action({ description: "Bliźniak", due_date: "2026-12-02" });
    open("/moj-dzien", answer(twin, other));

    expect(await columnEntries()).toEqual(["Bliźniak", "Bliźniak"]);
  });

  it("markup renders as text and a 1 000-character description with diacritics is shown whole", async () => {
    const marked = action({ description: "<img src=x onerror=alert(1)> <b>Pilne</b>" });
    const long = action({ description: "Żółć łąkowa ".repeat(84).slice(0, 1000) });
    open("/moj-dzien", answer(marked, long));

    const shown = await columnEntries();
    expect(shown[0]).toBe("<img src=x onerror=alert(1)> <b>Pilne</b>");
    expect(shown[1]).toHaveLength(1000);
    expect(shown[1]).toBe(long.description);
    expect(document.querySelector("img[src='x']")).toBeNull();
    expect(within(await column()).queryByText("Pilne", { selector: "b" })).toBeNull();
  });

  it("calendar: crossing Warsaw midnight on /moj-dzien gives a second read whose answer the column shows", async () => {
    const { calls } = open("/moj-dzien", inOrder(answer(A), answer(B)));
    expect(await columnEntries()).toEqual(["Zaległe A"]);

    // 2026-12-03T12:00Z is 13:00 in Warsaw; midnight is 11 hours on.
    act(() => {
      vi.advanceTimersByTime(11 * 60 * MINUTE + MINUTE + 1_000);
    });

    await vi.waitFor(async () => {
      expect(await columnEntries()).toEqual(["Dzisiejsze B"]);
    });
    expect(reads(calls)).toBe(2);
  });

  it("privacy: no description reaches the URL, the history or browser storage", async () => {
    const marker = "Opis-znacznik-410";
    const pushState = vi.spyOn(window.history, "pushState");
    const replaceState = vi.spyOn(window.history, "replaceState");
    const { user } = open("/moj-dzien", answer(action({ description: marker })));
    await columnEntries();
    await user.click(within(await column()).getByRole("link", { name: "Wszystkie zadania" }));

    expect(window.location.href).not.toContain(marker);
    expect(JSON.stringify(window.history.state)).not.toContain(marker);
    for (const call of [...pushState.mock.calls, ...replaceState.mock.calls]) {
      expect(JSON.stringify(call)).not.toContain(marker);
    }
    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);
  });

  it("G-5 A: an administrator-only session reads nothing and shows no column", async () => {
    const { calls } = open("/moj-dzien", answer(A), { roles: ["administrator"] });

    await screen.findByRole("region", { name: "Dzisiejsze wizyty" });
    await settle();
    expect(screen.queryByRole("region", { name: COLUMN })).toBeNull();
    expect(reads(calls)).toBe(0);
  });
});
