import { act, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { Action } from "../../../src/api/actions";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { mount } from "../../../src/mount";
import { action, ACTIONS_URL, actionList } from "../../support/actions-http";
import {
  REMINDERS_URL,
  reminders,
  remindersReads,
  SESSION_URL,
  stubAppApi,
  type AppReplySource,
} from "../../support/reminders-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-05 K-06: the signed-in app shows the server's count as a badge on the Zadania sidebar
// item on every screen (moved from "/" by EKO-1-42 G-1 A, C-2 A), and the server's due list on the landing screen, exactly as
// given; a failed or out-of-contract read fails closed as a load error, never as "nothing due"
// or 0. Mounted through the page entry (session gate and all), device in New York, every answer
// stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const AREA = "Przypomnienia";
const NOTHING_DUE = "Nic nie czeka na dziś";
const LOAD_FAILED = "Nie udało się wczytać przypomnień.";
const OVERDUE = "Po terminie";
const MANAGER = "Kierownik";

let unmount: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  act(() => unmount?.());
  unmount = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

function signIn(
  answer: AppReplySource,
  { path = "/", roles = ["rep"], routes = {} }: {
    path?: string;
    roles?: SessionInfo["roles"];
    routes?: Record<string, AppReplySource>;
  } = {},
) {
  const stub = stubAppApi({
    [`GET ${SESSION_URL}`]: { status: 200, body: session(roles) },
    [`GET ${REMINDERS_URL}`]: answer,
    ...routes,
  });
  window.history.replaceState(null, "", path);
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
  return stub;
}

async function dashboardLink(): Promise<HTMLElement> {
  const navigation = await screen.findByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation).getByRole("link", { name: "Pulpit" });
}

// The item that carries the count since EKO-1-42, so every absence is checked where it could show.
async function followUpsLink(): Promise<HTMLElement> {
  const navigation = await screen.findByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation).getByRole("link", { name: "Zadania" });
}

async function area(): Promise<HTMLElement> {
  return screen.findByRole("region", { name: AREA });
}

async function entries(): Promise<HTMLElement[]> {
  const list = await within(await area()).findByRole("list", { name: AREA });
  return within(list).getAllByRole("article");
}

function entry(description: string): HTMLElement {
  return screen.getByRole("article", { name: description });
}

// The number shown on the item, found by its text rather than a class (EKO-1-42 K-03).
function badgeOf(link: HTMLElement): string | null {
  return within(link).queryByText(/^\d+$/)?.textContent ?? null;
}

describe("K-06: where the reminders show", () => {
  it("after sign-in, / shows the reminders area with the list, with no navigation", async () => {
    signIn(reminders(action({ description: "Zadzwonić do sołtysa", due_date: "2026-12-01" })));

    const [only, ...rest] = await entries();
    expect(only).toHaveAccessibleName("Zadzwonić do sołtysa");
    expect(rest).toEqual([]);
    expect(window.location.pathname).toBe("/");
  });

  it.each(["/", "/klienci", "/zadania"])(
    "the count badge sits on the Zadania sidebar item on %s, and not on Pulpit",
    async (path) => {
      signIn(reminders(action(), action()), {
        path,
        routes: { [`GET ${ACTIONS_URL}`]: actionList() },
      });
      const link = await followUpsLink();

      await vi.waitFor(() => {
        expect(badgeOf(link)).toBe("2");
      });
      expect(link).toHaveAccessibleDescription("Zadania na dziś i zaległe: 2");
      // The badge adds no text to the item's name, so the destination keeps its name.
      expect(link).toHaveAccessibleName("Zadania");
      const dashboard = await dashboardLink();
      expect(dashboard).not.toHaveAccessibleDescription();
      expect(dashboard.textContent).toBe("Pulpit");
    },
  );

  it("the sidebar holds exactly the shell's destinations, in order (EKO-1-42 K-01)", async () => {
    signIn(reminders(action()));
    const link = await followUpsLink();
    await vi.waitFor(() => {
      expect(badgeOf(link)).toBe("1");
    });

    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
    const links = within(navigation).getAllByRole("link");
    const expected = [
      ["Pulpit", "/"],
      ["Mój dzień", "/moj-dzien"],
      ["Klienci", "/klienci"],
      ["Wizyty", "/wizyty"],
      ["Zadania", "/zadania"],
      ["Kalendarz Google", "/kalendarz-google"],
    ] as const;
    expect(links).toHaveLength(expected.length);
    expected.forEach(([name, href], index) => {
      expect(links[index]).toHaveAccessibleName(name);
      expect(links[index]).toHaveAttribute("href", href);
    });
  });
});

describe("K-06: each entry is the server's, shown as given", () => {
  it("description, status label and the Warsaw due day through formatDate", async () => {
    signIn(
      reminders(
        action({ description: "Przywieźć próbki", status: "in_progress", due_date: "2026-12-01" }),
      ),
    );
    await entries();

    const card = entry("Przywieźć próbki");
    expect(within(card).getByText("W toku", { selector: ".badge" })).toBeVisible();
    expect(within(card).getByText("Termin: 1 grudnia 2026")).toBeVisible();
    expect(card).not.toHaveTextContent("30 listopada");
  });

  it("contrast: the same past due day, only the entry the server flags Overdue shows the mark", async () => {
    signIn(
      reminders(
        action({ description: "Flagowane", due_date: "2026-11-20", overdue: true }),
        action({ description: "Bez flagi", due_date: "2026-11-20", overdue: false }),
      ),
    );
    await entries();

    expect(within(entry("Flagowane")).getByText(OVERDUE)).toBeVisible();
    expect(within(entry("Bez flagi")).queryByText(OVERDUE)).toBeNull();
  });

  it("the manager mark comes from the answer, not from the session's roles", async () => {
    signIn(
      reminders(
        action({ description: "Od kierownika", by_manager: true }),
        action({ description: "Własne", by_manager: false }),
      ),
      { roles: ["rep", "manager"] },
    );
    await entries();

    expect(within(entry("Od kierownika")).getByText(MANAGER)).toBeVisible();
    expect(within(entry("Własne")).queryByText(MANAGER)).toBeNull();
  });

  it("the server's order is kept, not sorted by due day or creation", async () => {
    signIn(
      reminders(
        action({ description: "Trzecie", due_date: "2026-12-01", created_at: "2026-11-30T08:00:00Z" }),
        action({ description: "Pierwsze", due_date: "2026-10-01", created_at: "2026-09-01T08:00:00Z" }),
        action({ description: "Drugie", due_date: "2026-11-01", created_at: "2026-10-01T08:00:00Z" }),
      ),
    );

    expect((await entries()).map((card) => card.querySelector("h3")?.textContent)).toEqual([
      "Trzecie",
      "Pierwsze",
      "Drugie",
    ]);
  });

  it("markup in a description renders as text", async () => {
    const markup = '<img src="x" alt="wstrzyknięte"><b>pogrubione</b>';
    signIn(reminders(action({ description: markup })));
    await entries();

    expect(entry(markup)).toBeVisible();
    expect(within(await area()).queryByRole("img")).toBeNull();
    expect(document.querySelector("b")).toBeNull();
  });

  it("a 1 000-character description with diacritics is shown whole", async () => {
    const long = "Zażółć gęślą jaźń. ".repeat(53).slice(0, 1000);
    signIn(reminders(action({ description: long })));
    await entries();

    expect(entry(long).querySelector("h3")?.textContent).toBe(long);
  });

  it("all entries are shown", async () => {
    const many = Array.from({ length: 101 }, (_, index) => action({ description: `Zadanie ${String(index)}` }));
    signIn(reminders(...many));

    expect(await entries()).toHaveLength(101);
    await vi.waitFor(async () => {
      expect(badgeOf(await followUpsLink())).toBe("101");
    });
  });
});

describe("K-06: nothing due against a failed read", () => {
  it("nothing due: no badge, and the area says nothing is due", async () => {
    signIn(reminders());

    expect(await within(await area()).findByText(NOTHING_DUE)).toBeVisible();
    const zadania = await followUpsLink();
    expect(badgeOf(zadania)).toBeNull();
    expect(zadania).not.toHaveAccessibleDescription();
    expect(zadania.textContent).toBe("Zadania");
    expect(screen.queryByText(LOAD_FAILED)).toBeNull();
  });

  it.each([
    ["a 500", { status: 500 as const, body: { detail: "error" } }],
    ["a 503", { status: 503 as const, body: { detail: "temporarily unavailable" } }],
  ])("contrast, %s: a load error and no badge, never nothing due or 0", async (_, reply) => {
    signIn(reply);

    expect(await within(await area()).findByText(LOAD_FAILED)).toBeVisible();
    const link = await followUpsLink();
    expect(badgeOf(link)).toBeNull();
    expect(link).not.toHaveAccessibleDescription();
    expect(link.textContent).toBe("Zadania");
    expect(screen.queryByText(NOTHING_DUE)).toBeNull();
  });

  it("a network failure: a load error and no badge", async () => {
    signIn(() => Promise.reject(new TypeError("Failed to fetch")));

    expect(await within(await area()).findByText(LOAD_FAILED)).toBeVisible();
    const zadania = await followUpsLink();
    expect(badgeOf(zadania)).toBeNull();
    expect(zadania).not.toHaveAccessibleDescription();
    expect(zadania.textContent).toBe("Zadania");
    expect(screen.queryByText(NOTHING_DUE)).toBeNull();
  });

  it.each([
    ["an unknown status", { status: "open" }],
    ["a non-boolean Overdue", { overdue: "true" }],
    ["a missing field", { owner_name: undefined }],
  ])("%s in one entry fails the whole list closed, shown as the load error", async (_, change) => {
    const good: Action = action({ description: "Dobre" });
    signIn({ status: 200, raw: JSON.stringify({ count: 2, items: [good, { ...action(), ...change }] }) });

    expect(await within(await area()).findByText(LOAD_FAILED)).toBeVisible();
    expect(screen.queryByRole("article", { name: "Dobre" })).toBeNull();
    const zadania = await followUpsLink();
    expect(badgeOf(zadania)).toBeNull();
    expect(zadania).not.toHaveAccessibleDescription();
    expect(zadania.textContent).toBe("Zadania");
  });
});

describe("K-06: privacy", () => {
  it("no description reaches the URL, the history or browser storage", async () => {
    const marker = "Opis-znacznik-405";
    const pushState = vi.spyOn(window.history, "pushState");
    const replaceState = vi.spyOn(window.history, "replaceState");
    signIn(reminders(action({ description: marker })));
    await entries();

    expect(window.location.href).not.toContain(marker);
    expect(JSON.stringify(window.history.state)).not.toContain(marker);
    for (const call of [...pushState.mock.calls, ...replaceState.mock.calls]) {
      expect(JSON.stringify(call)).not.toContain(marker);
    }
    // Nothing at all is stored, so no description can be.
    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);
  });
});

describe("A-01: a session holding neither rep nor manager asks for no reminders", () => {
  it("an administrator-only session reads nothing and shows no area and no badge", async () => {
    const { calls } = signIn(reminders(action()), { roles: ["administrator"] });

    expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    expect(remindersReads(calls)).toBe(0);
    expect(screen.queryByRole("region", { name: AREA })).toBeNull();
    const zadania = await followUpsLink();
    expect(badgeOf(zadania)).toBeNull();
    expect(zadania).not.toHaveAccessibleDescription();
    expect(zadania.textContent).toBe("Zadania");
  });

  it.each([[["rep"]], [["manager"]], [["rep", "manager"]]] as const)(
    "contrast: a session holding %j reads them",
    async (roles) => {
      const { calls } = signIn(reminders(action()), { roles: [...roles] });

      await entries();
      expect(remindersReads(calls)).toBeGreaterThan(0);
    },
  );
});
