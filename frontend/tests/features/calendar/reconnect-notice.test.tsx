import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  ACTION_MARKER,
  CUSTOMER_MARKER,
  inOrder,
  LINK_START_URL,
  linkState,
  openApp,
  statusReads,
  VISIT_CUSTOMER_MARKER,
} from "../../support/calendar-link-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-01 K-04 (SPA half; VIS-8, PRH-3; G-4 A): while the server reports "access lost", a
// reconnect notice sits in the shell on every routed page, survives navigation and a reload,
// cannot be dismissed, and carries no customer or visit value; it goes once the server reports
// "linked". Its wording is decided at gate 1 (G-4) and claimed here only by its name.
inDeviceZone();

const NOTICE = "Połącz ponownie Kalendarz Google";
const MARKERS = [CUSTOMER_MARKER, ACTION_MARKER, VISIT_CUSTOMER_MARKER];

// Every routed page and the text of its own content, so the page is known to have rendered.
const PAGES = [
  ["/", "Pulpit", ACTION_MARKER],
  ["/klienci", "Klienci", CUSTOMER_MARKER],
  ["/wizyty", "Wizyty", VISIT_CUSTOMER_MARKER],
  ["/moj-dzien", "Mój dzień", VISIT_CUSTOMER_MARKER],
  ["/zadania", "Zadania", ACTION_MARKER],
  ["/kalendarz-google", "Kalendarz Google", null],
] as const;

let close: (() => void) | undefined;
let assign: MockInstance<(url: string) => void>;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(...args: Parameters<typeof openApp>) {
  const app = openApp(...args);
  close = app.unmount;
  return app;
}

describe("K-04: the reconnect notice is shell-level, persistent and value-free", () => {
  it.each(PAGES)("on %s the notice shows beside the page's own content", async (path, heading, marker) => {
    open(path, linkState("access_lost"));

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
    const notice = await screen.findByRole("region", { name: NOTICE });
    expect(notice).toBeVisible();
    expect(within(screen.getByRole("main")).queryByRole("region", { name: NOTICE })).toBeNull();
    if (marker !== null) {
      // Contrast: the planted value does reach the page, just not the notice.
      expect(await screen.findAllByText(marker, { exact: false })).not.toHaveLength(0);
    }
    for (const planted of MARKERS) {
      expect(notice.textContent).not.toContain(planted);
    }
  });

  it("contrast: the same rep with the status 'linked' sees no notice", async () => {
    const { calls } = open("/", linkState("linked"));

    expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    await waitFor(() => {
      expect(statusReads(calls)).toBeGreaterThan(0);
    });
    expect(await screen.findAllByText(ACTION_MARKER)).not.toHaveLength(0);
    expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
  });

  it("stays across in-app navigation and offers no way to dismiss it", async () => {
    open("/", linkState("access_lost"));
    const user = userEvent.setup({ delay: null });
    const notice = await screen.findByRole("region", { name: NOTICE });
    const buttons = within(notice).queryAllByRole("button");
    expect(buttons.map((button) => button.textContent)).toEqual(["Połącz ponownie"]);

    await user.click(screen.getByRole("link", { name: "Klienci" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Klienci" })).toBeVisible();
    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();

    await user.click(screen.getByRole("link", { name: "Pulpit" }));
    expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();
  });

  it("shows again after a reload, read from the server and from no browser storage", async () => {
    const first = open("/zadania", linkState("access_lost"));
    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();
    first.unmount();
    close = undefined;
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    const second = open("/zadania", linkState("access_lost"));
    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();
    expect(statusReads(second.calls)).toBeGreaterThan(0);
  });

  it("goes at the next status read once the server reports 'linked' (a relink in another tab)", async () => {
    const { calls } = open("/", inOrder(linkState("access_lost"), linkState("access_lost"), linkState("linked")));
    const user = userEvent.setup({ delay: null });
    expect(await screen.findByRole("region", { name: NOTICE })).toBeVisible();
    const before = statusReads(calls);

    await user.click(screen.getByRole("link", { name: "Klienci" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Klienci" })).toBeVisible();
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
    });
    expect(statusReads(calls)).toBeGreaterThan(before);
  });

  it("its button starts a relink: the start answer's address is opened, nothing else sent", async () => {
    const { calls } = open("/", linkState("access_lost"), {
      routes: {
        [`POST ${LINK_START_URL}`]: {
          status: 200,
          body: { consent_url: "https://accounts.example.test/o/oauth2/auth?state=s-1" },
        },
      },
    });
    const user = userEvent.setup({ delay: null });
    const notice = await screen.findByRole("region", { name: NOTICE });

    await user.click(within(notice).getByRole("button", { name: "Połącz ponownie" }));

    await waitFor(() => {
      expect(assign).toHaveBeenCalledExactlyOnceWith(
        "https://accounts.example.test/o/oauth2/auth?state=s-1",
      );
    });
    const starts = calls.filter((call) => call.method === "POST" && call.url === LINK_START_URL);
    expect(starts.map((call) => call.body)).toEqual([{}]);
  });
});
