import { screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { pageNavigation } from "../src/api/navigation";
import { linkState, openApp } from "./support/calendar-link-http";
import { inDeviceZone } from "./support/zone";

// EKO-1-42 K-02 edge, recorded by QA: a session without `rep` on a calendar path has no
// Kalendarz Google item, so no navigation item is current there. The criterion allows "at most
// one" current element; this pins which: none. The screen shows its own refusal, and the
// breadcrumb still names the section. Contrast: the same path with `rep` added marks exactly the
// Kalendarz Google item.
inDeviceZone();

let close: (() => void) | undefined;

beforeAll(async () => {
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

async function openAt(href: string, roles: SessionInfo["roles"]) {
  const app = openApp(href, linkState("linked"), { roles });
  close = app.unmount;
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
}

describe("K-02 edge (QA record): a calendar path without rep", () => {
  it.each(["/kalendarz-google", "/google-link/callback"])(
    "a manager-only session on %s: no item is current, and the screen refuses on its own",
    async (href) => {
      await openAt(href, ["manager"]);

      expect(await screen.findByText(/Kalendarz Google łączą tylko przedstawiciele handlowi/)).toBeVisible();
      const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
      expect(within(navigation).queryByRole("link", { name: "Kalendarz Google" })).toBeNull();
      expect(document.querySelectorAll("[aria-current]")).toHaveLength(0);
      expect(within(navigation).getByRole("link", { name: "Pulpit" })).not.toHaveAttribute("aria-current");
      expect(screen.getByRole("banner").querySelector("strong")).toHaveTextContent("Kalendarz Google");
    },
  );

  it.each(["/kalendarz-google", "/google-link/callback"])(
    "contrast: with rep added on %s, exactly the Kalendarz Google item is current",
    async (href) => {
      await openAt(href, ["rep", "manager"]);

      const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
      const current = document.querySelectorAll("[aria-current]");
      expect(current).toHaveLength(1);
      expect(current[0]).toBe(within(navigation).getByRole("link", { name: "Kalendarz Google" }));
    },
  );
});
