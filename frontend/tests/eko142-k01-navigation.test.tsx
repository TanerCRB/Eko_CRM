import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { pageNavigation } from "../src/api/navigation";
import { App } from "../src/App";
import { linkState, openApp } from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 K-01: every signed-in session gets the same ordered destinations in the main
// navigation, Kalendarz Google last and only for a session holding `rep` (EKO-5-01 K-03); each
// destination has exactly one link in the document, and an ordinary click stays in the SPA.
inDeviceZone();

const FIVE = [
  ["Pulpit", "/"],
  ["Mój dzień", "/moj-dzien"],
  ["Klienci", "/klienci"],
  ["Wizyty", "/wizyty"],
  ["Zadania", "/zadania"],
] as const;
const CALENDAR = ["Kalendarz Google", "/kalendarz-google"] as const;
const SIX = [...FIVE, CALENDAR];

let close: (() => void) | undefined;
let assign: MockInstance<(url: string) => void>;

beforeAll(async () => {
  await import("../src/features/Klienci");
  await import("../src/features/Wizyty");
  await import("../src/features/Zadania");
  await import("../src/features/KalendarzGoogle");
});

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

async function signedIn(roles: SessionInfo["roles"], href = "/") {
  const app = openApp(href, linkState("linked"), { roles });
  close = app.unmount;
  await screen.findByRole("heading", { level: 1 });
  return app;
}

function navigation(): HTMLElement {
  return screen.getByRole("navigation", { name: "Nawigacja główna" });
}

async function remindersAnswered() {
  await vi.waitFor(() => {
    expect(within(navigation()).getByRole("link", { name: "Zadania" })).toHaveAccessibleDescription(
      "Zadania na dziś i zaległe: 1",
    );
  });
}

function listed(): [string, string | null][] {
  return within(navigation())
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
}

describe("K-01: the ordered destinations", () => {
  it.each([
    [["rep"], SIX],
    [["manager"], FIVE],
    [["administrator"], FIVE],
    [["rep", "manager"], SIX],
    [[], FIVE],
    [["rep", "rep"], SIX],
  ] as [SessionInfo["roles"], readonly (readonly [string, string])[]][])(
    "a session holding %j gets exactly the expected items, in order",
    async (roles, expected) => {
      await signedIn(roles);

      const links = within(navigation()).getAllByRole("link");
      expect(links).toHaveLength(expected.length);
      expected.forEach(([label, href], index) => {
        const link = links[index];
        expect(link).toHaveAccessibleName(label);
        expect(link).toHaveAttribute("href", href);
      });
    },
  );

  it("contrast: adding rep to a manager adds Kalendarz Google last and changes nothing else", async () => {
    // QA: both snapshots are taken once the reminders read has answered, so the Zadania item's
    // text (which includes its count) is compared in the same state; without this wait the
    // comparison raced the read and failed under load.
    await signedIn(["manager"]);
    await remindersAnswered();
    const manager = listed();
    close?.();
    close = undefined;
    await signedIn(["rep", "manager"]);
    await remindersAnswered();
    const both = listed();

    expect(both.slice(0, 5)).toEqual(manager);
    expect(both[5]).toEqual([CALENDAR[0], CALENDAR[1]]);
    expect(both).toHaveLength(6);
  });

  it("without a session the five items are offered and no Kalendarz Google", () => {
    window.history.replaceState(null, "", "/");
    render(<App />);

    expect(within(navigation()).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(
      FIVE.map(([, href]) => href),
    );
    expect(screen.queryByRole("link", { name: "Kalendarz Google" })).toBeNull();
  });
});

describe("K-01: icons, caption and the navigation's other control", () => {
  it("each item's icon is hidden from assistive technology and the name is the label alone", async () => {
    await signedIn(["manager"]);

    for (const [label] of FIVE) {
      const link = within(navigation()).getByRole("link", { name: label });
      const icon = link.querySelector("svg");
      expect(icon).not.toBeNull();
      expect(icon).toHaveAttribute("aria-hidden", "true");
      expect(icon?.querySelector("title")).toBeNull();
      expect(link).toHaveAccessibleName(label);
    }
  });

  it("the caption sits in the navigation, inside no link", async () => {
    await signedIn(["rep"]);

    const caption = within(navigation()).getByText("Twoje miejsce pracy");
    expect(caption.closest("a")).toBeNull();
    for (const link of within(navigation()).getAllByRole("link")) {
      expect(link).not.toHaveTextContent("Twoje miejsce pracy");
    }
  });

  it("the only other control in the navigation is the logout button in Konto", async () => {
    await signedIn(["rep"]);

    const [logout, ...others] = within(navigation()).getAllByRole("button");
    expect(others).toEqual([]);
    expect(logout).toHaveAccessibleName("Wyloguj się");
    expect(within(screen.getByRole("region", { name: "Konto" })).getByRole("button")).toBe(logout);
  });
});

describe("K-01: one link per destination, and the dashboard without its welcome panel", () => {
  it("on / the document has exactly one link per destination name and no welcome panel", async () => {
    await signedIn(["rep"]);

    for (const [label] of SIX) {
      expect(screen.getAllByRole("link", { name: label })).toHaveLength(1);
    }
    expect(screen.queryByRole("region", { name: "Eko CRM działa" })).toBeNull();
    expect(screen.getByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    expect(screen.getByText("Pierwsze funkcje pojawią się w kolejnych wydaniach.")).toBeVisible();
    expect(await screen.findByRole("region", { name: "Przypomnienia" })).toBeVisible();
  });
});

// Records whether the app prevented the click, then stops jsdom from following the link.
function defaultPreventedOf(target: HTMLElement, init: Parameters<typeof fireEvent.click>[1]) {
  let prevented: boolean | undefined;
  const record = (event: Event) => {
    prevented = event.defaultPrevented;
    event.preventDefault();
  };
  window.addEventListener("click", record);
  fireEvent.click(target, init);
  window.removeEventListener("click", record);
  return prevented;
}

describe("K-01: activation stays in the SPA", () => {
  it.each(SIX)("an ordinary click on %s pushes its href once and loads no page", async (label, href) => {
    await signedIn(["rep"], label === "Pulpit" ? "/zadania" : "/");
    const pushState = vi.spyOn(window.history, "pushState");

    expect(defaultPreventedOf(within(navigation()).getByRole("link", { name: label }), { button: 0 })).toBe(true);

    expect(pushState).toHaveBeenCalledExactlyOnceWith(null, "", href);
    expect(window.location.pathname).toBe(href);
    expect(assign).not.toHaveBeenCalled();
  });

  it.each([
    ["Ctrl", { button: 0, ctrlKey: true }],
    ["Meta", { button: 0, metaKey: true }],
    ["Shift", { button: 0, shiftKey: true }],
    ["Alt", { button: 0, altKey: true }],
    ["middle-button", { button: 1 }],
  ])("a %s click is left to the browser and pushes nothing", async (_label, init) => {
    await signedIn(["rep"]);
    const pushState = vi.spyOn(window.history, "pushState");

    for (const [label] of SIX) {
      expect(defaultPreventedOf(within(navigation()).getByRole("link", { name: label }), init)).toBe(false);
    }
    expect(pushState).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/");
  });
});

describe("K-01: the ≤700px menu", () => {
  it("every item of a rep's navigation is reachable in the opened menu, and choosing one closes it", async () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn((query: string) => ({
        matches: query === "(max-width: 700px)",
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
    await signedIn(["rep"]);
    const user = userEvent.setup({ delay: null });
    const menu = screen.getByRole("button", { name: "Otwórz lub zamknij nawigację" });

    for (const [label, href] of SIX) {
      expect(navigation()).toHaveAttribute("inert");
      await user.click(menu);
      expect(navigation()).not.toHaveAttribute("inert");
      await user.click(within(navigation()).getByRole("link", { name: label }));
      expect(window.location.pathname).toBe(href);
      expect(menu).toHaveAttribute("aria-expanded", "false");
    }
  });
});
