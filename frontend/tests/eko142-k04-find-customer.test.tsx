import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { pageNavigation } from "../src/api/navigation";
import {
  type CalendarSource,
  CUSTOMERS_URL,
  linkState,
  openApp,
  problem,
} from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 K-04: "Znajdź klienta" lands on exactly `/klienci` with focus in the customer search;
// on `/klienci` it only moves focus there. The focus request never rides in the location or the
// history (ADR-0005-C13), and there is no single-key "/" shortcut.
inDeviceZone();

const CUSTOMER_ID = "5e6f7a8b-0000-4000-8000-000000014211";
const VISIT_ID = "5e6f7a8b-0000-4000-8000-000000014212";
const SEARCH = "Szukaj klientów";
const TERM = "Kow";

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../src/features/Klienci");
  await import("../src/features/Wizyty");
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

async function openAt(
  href: string,
  { roles = ["rep"], routes = {} }: { roles?: SessionInfo["roles"]; routes?: Record<string, CalendarSource> } = {},
) {
  const app = openApp(href, linkState("linked"), {
    roles,
    routes: {
      [`GET /api/customers/${CUSTOMER_ID}`]: problem(404, "not found"),
      [`GET /api/visits/${VISIT_ID}`]: problem(404, "not found"),
      ...routes,
    },
  });
  close = app.unmount;
  await screen.findByRole("heading", { level: 1 });
  return { ...app, user: userEvent.setup({ delay: null }) };
}

function trigger(): HTMLElement {
  return within(screen.getByRole("banner")).getByRole("button", { name: "Znajdź klienta" });
}

async function searchFocused() {
  const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
  await vi.waitFor(() => {
    expect(searchbox).toHaveFocus();
  });
  return searchbox;
}

function landedOnCustomers() {
  expect(window.location.pathname).toBe("/klienci");
  expect(window.location.search).toBe("");
  expect(window.location.hash).toBe("");
  expect(window.history.state).toBeNull();
}

function customerListReads(calls: ReturnType<typeof openApp>["calls"]): number {
  return calls.filter((call) => call.method === "GET" && new URL(call.url, "http://localhost").pathname === CUSTOMERS_URL)
    .length;
}

describe("K-04: the trigger lands on /klienci with focus in the search", () => {
  it.each(["/", `/wizyty/${VISIT_ID}`, `/klienci/${CUSTOMER_ID}`, "/zadania"])(
    "from %s, a click lands on exactly /klienci and focuses the search",
    async (href) => {
      const { user } = await openAt(href);

      await user.click(trigger());

      await searchFocused();
      landedOnCustomers();
    },
  );

  it.each(["/", `/wizyty/${VISIT_ID}`, `/klienci/${CUSTOMER_ID}`, "/zadania"])(
    "from %s, Enter on the trigger lands on exactly /klienci and focuses the search",
    async (href) => {
      const { user } = await openAt(href);

      trigger().focus();
      await user.keyboard("{Enter}");

      await searchFocused();
      landedOnCustomers();
    },
  );

  it("contrast: the Klienci item reaches the same /klienci, but focus is not in the search", async () => {
    const { user } = await openAt("/");
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });

    await user.click(within(navigation).getByRole("link", { name: "Klienci" }));

    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await screen.findByRole("table", { name: "Lista klientów" });
    landedOnCustomers();
    expect(searchbox).not.toHaveFocus();
  });

  it("a request is used once: a later arrival at /klienci through the item does not focus the search", async () => {
    const { user } = await openAt("/");
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });

    await user.click(trigger());
    await searchFocused();
    await user.click(within(navigation).getByRole("link", { name: "Pulpit" }));
    await screen.findByRole("heading", { level: 1, name: "Pulpit" });
    await user.click(within(navigation).getByRole("link", { name: "Klienci" }));

    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await screen.findByRole("table", { name: "Lista klientów" });
    expect(searchbox).not.toHaveFocus();
  });

  it("activated twice from /: one history entry, focus in the search", async () => {
    const { user } = await openAt("/");
    const pushState = vi.spyOn(window.history, "pushState");

    await user.click(trigger());
    await user.click(trigger());

    await searchFocused();
    landedOnCustomers();
    expect(pushState).toHaveBeenCalledExactlyOnceWith(null, "", "/klienci");
  });

  it("a list read failing with 500 still leaves the search rendered and focused", async () => {
    const { user } = await openAt("/", { routes: { [`GET ${CUSTOMERS_URL}`]: problem(500, "internal error") } });

    await user.click(trigger());

    await searchFocused();
    landedOnCustomers();
  });

  it("an administrator-only session lands and focuses the same way", async () => {
    const { user } = await openAt("/", { roles: ["administrator"] });

    await user.click(trigger());

    await searchFocused();
    landedOnCustomers();
  });
});

describe("K-04: on /klienci the trigger only moves focus", () => {
  it("keeps the typed term, pushes nothing and reads the list no more", async () => {
    const { user, calls } = await openAt("/klienci");
    const searchbox = await screen.findByRole("searchbox", { name: SEARCH });
    await user.type(searchbox, TERM);
    await vi.waitFor(() => {
      expect(calls.some((call) => call.url.includes(`q=${TERM}`))).toBe(true);
    });
    await screen.findByRole("table", { name: "Lista klientów" });
    const pushState = vi.spyOn(window.history, "pushState");
    const replaceState = vi.spyOn(window.history, "replaceState");
    const reads = customerListReads(calls);

    await user.click(trigger());

    expect(await searchFocused()).toBe(searchbox);
    expect(searchbox).toHaveValue(TERM);
    expect(pushState).not.toHaveBeenCalled();
    await new Promise((settle) => setTimeout(settle, 350));
    expect(customerListReads(calls)).toBe(reads);
    for (const call of [...pushState.mock.calls, ...replaceState.mock.calls]) {
      expect(JSON.stringify(call)).not.toContain(TERM);
    }
    expect(window.location.href).not.toContain(TERM);
    landedOnCustomers();
  });
});

describe("K-04: no single-key shortcut", () => {
  it("the banner shows no kbd hint", async () => {
    await openAt("/zadania");

    expect(screen.getByRole("banner").querySelector("kbd")).toBeNull();
  });

  it('pressing "/" with focus on the page changes neither the location nor the focus', async () => {
    const { user } = await openAt("/zadania");
    const pushState = vi.spyOn(window.history, "pushState");
    const before = document.activeElement;

    await user.keyboard("/");

    expect(window.location.pathname).toBe("/zadania");
    expect(document.activeElement).toBe(before);
    expect(pushState).not.toHaveBeenCalled();
  });
});
