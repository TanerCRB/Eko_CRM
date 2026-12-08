import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { mount } from "../../../src/mount";
import { action, ACTIONS_URL, actionList, statusUrl } from "../../support/actions-http";
import { REMINDERS_URL, reminders, SESSION_URL, stubAppApi } from "../../support/reminders-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-05 K-05, the SPA's half: with due actions on screen and after an accepted change, nothing
// reaches for the browser's notification, service-worker or push interfaces, nothing is stored in
// the browser, and every request goes to the API's own path. Synthetic values only (ADR-0005).
inDeviceZone();

const GUARDED: readonly [object, string][] = [
  [window, "Notification"],
  [window, "PushManager"],
  [window.navigator, "serviceWorker"],
];

let unmount: (() => void) | undefined;
let touched: string[] = [];

beforeAll(async () => {
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
  touched = [];
  for (const [owner, name] of GUARDED) {
    Object.defineProperty(owner, name, {
      configurable: true,
      get() {
        touched.push(name);
        throw new Error(`${name} must not be used`);
      },
    });
  }
});

afterEach(() => {
  act(() => unmount?.());
  unmount = undefined;
  document.body.innerHTML = "";
  for (const [owner, name] of GUARDED) {
    Reflect.deleteProperty(owner, name);
  }
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const SESSION: SessionInfo = {
  subject: "synthetic-subject-0001",
  name: "Anna Testowa",
  roles: ["rep"],
};

describe("K-05: the reminders send no notification and store nothing", () => {
  it("with due actions shown and a change accepted, no notification interface is touched", async () => {
    const due = action({ description: "Opis-znacznik-K05", due_date: "2026-11-20", overdue: true });
    const { calls } = stubAppApi({
      [`GET ${SESSION_URL}`]: { status: 200, body: SESSION },
      [`GET ${REMINDERS_URL}`]: reminders(due),
      [`GET ${ACTIONS_URL}`]: actionList(due),
      [`POST ${statusUrl(due.id)}`]: { status: 200, body: { ...due, status: "done" } },
    });
    window.history.replaceState(null, "", "/");
    document.body.innerHTML = '<div id="root"></div>';
    act(() => {
      unmount = mount(document);
    });
    const user = userEvent.setup({ delay: null });

    const area = await screen.findByRole("region", { name: "Przypomnienia" });
    expect(await within(area).findByRole("article", { name: "Opis-znacznik-K05" })).toBeVisible();
    // EKO-1-42 (C-3 A): reached through the main navigation since the welcome panel went.
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
    await user.click(within(navigation).getByRole("link", { name: "Zadania" }));
    const card = await screen.findByRole("article", { name: "Opis-znacznik-K05" });
    await user.click(within(card).getByRole("button", { name: "Wykonane" }));
    await screen.findByText("Status zadania zmieniony.");

    expect(touched).toEqual([]);
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.filter((call) => !call.url.startsWith("/api/"))).toEqual([]);
    expect(window.localStorage).toHaveLength(0);
    expect(window.sessionStorage).toHaveLength(0);

    // The traps are live: a read of any of them would have been recorded and thrown.
    for (const [owner, name] of GUARDED) {
      expect(() => {
        Reflect.get(owner, name);
      }).toThrow(`${name} must not be used`);
    }
    expect(touched).toEqual(GUARDED.map(([, name]) => name));
  });
});
