import { screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { pageNavigation } from "../src/api/navigation";
import { linkState, openApp, problem } from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 K-02: on every path exactly one element is current, the navigation item of the
// section shown, and the topbar breadcrumb reads "Pulpit › <section>", with "Pulpit" alone on `/`.
inDeviceZone();

const CUSTOMER_ID = "5e6f7a8b-0000-4000-8000-000000014201";
const VISIT_ID = "5e6f7a8b-0000-4000-8000-000000014202";

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../src/features/Klienci");
  await import("../src/features/Wizyty");
  await import("../src/features/Zadania");
  await import("../src/features/KalendarzGoogle");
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

async function openAt(href: string, roles: SessionInfo["roles"] = ["rep"]) {
  const app = openApp(href, linkState("linked"), {
    roles,
    routes: {
      [`GET /api/customers/${CUSTOMER_ID}`]: problem(404, "not found"),
      [`GET /api/visits/${VISIT_ID}`]: problem(404, "not found"),
    },
  });
  close = app.unmount;
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
}

function banner(): HTMLElement {
  return screen.getByRole("banner");
}

// What the breadcrumb says aloud: its children's text, skipping anything hidden from assistive
// technology.
function spoken(crumb: Element): string {
  return Array.from(crumb.children)
    .filter((child) => child.getAttribute("aria-hidden") !== "true")
    .map((child) => child.textContent)
    .join(" ");
}

function crumbOf(root: HTMLElement): HTMLElement {
  const crumb = root.parentElement;
  if (crumb === null) {
    throw new Error("the breadcrumb root has no container");
  }
  return crumb;
}

const SECTIONS: [string, string][] = [
  ["/moj-dzien", "Mój dzień"],
  ["/klienci", "Klienci"],
  ["/klienci/nowy", "Klienci"],
  [`/klienci/${CUSTOMER_ID}`, "Klienci"],
  ["/klienci/", "Klienci"],
  ["/wizyty", "Wizyty"],
  ["/wizyty/nowa", "Wizyty"],
  [`/wizyty/${VISIT_ID}`, "Wizyty"],
  ["/zadania", "Zadania"],
  ["/kalendarz-google", "Kalendarz Google"],
  ["/google-link/callback", "Kalendarz Google"],
];

describe("K-02: one current item and the breadcrumb, per path", () => {
  it.each(SECTIONS)("on %s the current item is %s and the breadcrumb reads Pulpit › it", async (href, section) => {
    await openAt(href);

    const current = document.querySelectorAll("[aria-current]");
    expect(current).toHaveLength(1);
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
    expect(current[0]).toBe(within(navigation).getByRole("link", { name: section }));
    expect(current[0]).toHaveAttribute("aria-current", "page");

    const strong = banner().querySelectorAll("strong");
    expect(strong).toHaveLength(1);
    expect(strong[0]).toHaveTextContent(section);
    const root = within(banner()).getByText("Pulpit");
    const crumb = crumbOf(root);
    expect(crumb).toContainElement(strong[0] ?? null);
    expect(spoken(crumb)).toBe(`Pulpit ${section}`);
    const separators = Array.from(crumb.children).filter((child) => child !== root && child !== strong[0]);
    expect(separators).not.toHaveLength(0);
    for (const separator of separators) {
      expect(separator).toHaveAttribute("aria-hidden", "true");
    }
    expect(within(banner()).queryByRole("link")).toBeNull();
  });

  it.each(["/", "/nieznana", "/wizytyx", "/klienci-x"])(
    "on %s Pulpit is current and the breadcrumb reads Pulpit once, as text",
    async (href) => {
      await openAt(href);

      const current = document.querySelectorAll("[aria-current]");
      expect(current).toHaveLength(1);
      expect(current[0]).toHaveAccessibleName("Pulpit");
      expect(current[0]).toHaveAttribute("href", "/");

      expect(banner().querySelector("strong")).toBeNull();
      const [root, ...again] = within(banner()).getAllByText(/Pulpit/);
      expect(again).toEqual([]);
      expect(root?.closest("a")).toBeNull();
      expect(spoken(crumbOf(root ?? banner()))).toBe("Pulpit");
      expect(within(banner()).queryByRole("link")).toBeNull();
    },
  );

  it("contrast: on /moj-dzien Wizyty is not current, on /wizyty Mój dzień is not", async () => {
    await openAt("/moj-dzien");
    let navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
    expect(within(navigation).getByRole("link", { name: "Wizyty" })).not.toHaveAttribute("aria-current");
    expect(within(navigation).getByRole("link", { name: "Mój dzień" })).toHaveAttribute("aria-current", "page");
    close?.();
    close = undefined;

    await openAt("/wizyty");
    navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
    expect(within(navigation).getByRole("link", { name: "Mój dzień" })).not.toHaveAttribute("aria-current");
    expect(within(navigation).getByRole("link", { name: "Wizyty" })).toHaveAttribute("aria-current", "page");
  });

  it("a session without rep on /kalendarz-google has no calendar item and at most one current element", async () => {
    await openAt("/kalendarz-google", ["manager"]);

    expect(screen.queryByRole("link", { name: "Kalendarz Google" })).toBeNull();
    expect(document.querySelectorAll("[aria-current]").length).toBeLessThanOrEqual(1);
  });
});
