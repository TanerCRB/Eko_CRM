import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { pageNavigation } from "../src/api/navigation";
import { action } from "./support/actions-http";
import {
  type CalendarReply,
  type CalendarSource,
  deferredReply,
  linkState,
  openApp,
  problem,
  REMINDERS_URL,
} from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 K-03: the reminders count from EKO-4-05 sits on the Zadania item, under EKO-4-05's
// unchanged rules, and the Pulpit item never carries it. Every absence is checked on Zadania, the
// item that can carry the count, by its description and its text, never by a class.
inDeviceZone();

const AREA = "Przypomnienia";
const LOAD_FAILED = "Nie udało się wczytać przypomnień.";
const NOTHING_DUE = "Nic nie czeka na dziś";

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../src/features/Klienci");
  await import("../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function due(count: number): CalendarReply {
  const items = Array.from({ length: count }, (_, index) => action({ description: `Zadanie ${String(index)}` }));
  return { status: 200, body: { count, items } };
}

function open(href: string, answer: CalendarSource, roles: SessionInfo["roles"] = ["rep"]) {
  const app = openApp(href, linkState("linked"), { roles, routes: { [`GET ${REMINDERS_URL}`]: answer } });
  close = app.unmount;
  return app;
}

function item(name: string): HTMLElement {
  const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
  return within(navigation).getByRole("link", { name });
}

function carriesNoCount(link: HTMLElement, label: string) {
  expect(link).not.toHaveAccessibleDescription();
  expect(link).toHaveAccessibleName(label);
  expect(link.textContent).toBe(label);
}

async function countShown(expected: number) {
  await vi.waitFor(() => {
    expect(item("Zadania")).toHaveAccessibleDescription(`Zadania na dziś i zaległe: ${String(expected)}`);
  });
  const link = item("Zadania");
  expect(link).toHaveAccessibleName("Zadania");
  expect(within(link).getByText(String(expected))).toBeVisible();
}

describe("K-03: the count is on Zadania, never on Pulpit", () => {
  it.each(["/", "/klienci", "/zadania"])("with 2 due on %s, Zadania carries 2 and Pulpit nothing", async (href) => {
    open(href, due(2));

    await countShown(2);
    carriesNoCount(item("Pulpit"), "Pulpit");
  });

  it.each(["/", "/klienci", "/zadania"])("contrast, one due on %s: Zadania shows 1, Pulpit nothing", async (href) => {
    open(href, due(1));

    await countShown(1);
    carriesNoCount(item("Pulpit"), "Pulpit");
  });

  it("150 due are shown as given, with no cap", async () => {
    open("/", due(150));

    await countShown(150);
  });
});

describe("K-03: no count on Zadania under EKO-4-05's rules", () => {
  it("nothing due: the area says so, and Zadania carries no count, never 0", async () => {
    open("/", due(0));

    expect(await within(await screen.findByRole("region", { name: AREA })).findByText(NOTHING_DUE)).toBeVisible();
    carriesNoCount(item("Zadania"), "Zadania");
  });

  it.each([
    ["a 500", problem(500, "internal error")],
    ["a 503", problem(503, "temporarily unavailable")],
    ["a network failure", "network-error" as const],
    [
      "a malformed entry",
      { status: 200, raw: JSON.stringify({ count: 1, items: [{ ...action(), status: "open" }] }) } as const,
    ],
  ])("%s: a load error, and Zadania carries no count", async (_label, answer: CalendarReply) => {
    open("/", answer);

    expect(await within(await screen.findByRole("region", { name: AREA })).findByText(LOAD_FAILED)).toBeVisible();
    carriesNoCount(item("Zadania"), "Zadania");
    carriesNoCount(item("Pulpit"), "Pulpit");
  });

  it("an administrator-only session: Zadania carries no count", async () => {
    open("/", due(2), ["administrator"]);

    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await new Promise((settle) => setTimeout(settle, 50));
    carriesNoCount(item("Zadania"), "Zadania");
  });

  it("a read still pending, also across a navigation: no count until answered, and one read", async () => {
    const answer = deferredReply();
    const { calls } = open("/", () => answer.promise);
    const user = userEvent.setup({ delay: null });

    const reads = () => calls.filter((call) => call.method === "GET" && call.url === REMINDERS_URL).length;

    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await vi.waitFor(() => {
      expect(reads()).toBeGreaterThan(0);
    });
    // The page entry runs in StrictMode, whose development double effect sends the sign-in read
    // twice; what counts here is that moving between screens adds none.
    const signIn = reads();
    carriesNoCount(item("Zadania"), "Zadania");
    await user.click(item("Klienci"));
    expect(await screen.findByRole("heading", { level: 1, name: "Klienci" })).toBeVisible();
    carriesNoCount(item("Zadania"), "Zadania");

    answer.resolve(due(3));
    await countShown(3);
    expect(reads()).toBe(signIn);
  });
});
