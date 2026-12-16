import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  ACTION_MARKER,
  CUSTOMER_MARKER,
  LINK_COMPLETE_URL,
  linkState,
  openApp,
  statusReads,
  VISIT_CUSTOMER_MARKER,
} from "../../support/calendar-link-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-02 Q-A5 A (SPA half): a link the server stores as "held unused" reads `held`. The shell
// then tells the rep, on every routed page, that the link exists but no visit is written to that
// calendar yet; the notice carries no customer or visit value and offers no action. Its wording
// is the human's (EKO-5-05 C-10): the relink comparison is pending, or none of the owner's events
// were found, so the text tells the rep to relink the previous Google account if another was used.
inDeviceZone();

const HELD_NOTICE = "Wizyty nie są zapisywane w Kalendarzu Google";
const HELD_BODY =
  "Kalendarz Google jest połączony, ale Eko CRM jeszcze nie zapisuje w nim wizyt, bo nie potwierdził, że to ten sam kalendarz co przy poprzednim połączeniu. Jeśli połączono inne konto Google, połącz ponownie poprzednie. Twoje wizyty są zapisane w Eko CRM.";
const RECONNECT_NOTICE = "Połącz ponownie Kalendarz Google";
const MARKERS = [CUSTOMER_MARKER, ACTION_MARKER, VISIT_CUSTOMER_MARKER];
const CALLBACK_HREF = "/google-link/callback?state=state-held-1&code=code-held-1";

const PAGES = [
  ["/", "Pulpit", ACTION_MARKER],
  ["/klienci", "Klienci", CUSTOMER_MARKER],
  ["/wizyty", "Wizyty", VISIT_CUSTOMER_MARKER],
  ["/moj-dzien", "Mój dzień", null],
  ["/zadania", "Zadania", ACTION_MARKER],
  ["/kalendarz-google", "Kalendarz Google", null],
] as const;

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
  await import("../../../src/features/Klienci");
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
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

describe("Q-A5 A: a held link is shown as a shell notice that nothing reaches the calendar", () => {
  it.each(PAGES)("on %s the held notice shows in the shell, value-free", async (path, heading, marker) => {
    open(path, linkState("held"));

    expect(await screen.findByRole("heading", { level: 1, name: heading })).toBeVisible();
    const notice = await screen.findByRole("region", { name: HELD_NOTICE });
    expect(notice).toBeVisible();
    expect(notice).toHaveTextContent(HELD_BODY);
    expect(within(screen.getByRole("main")).queryByRole("region", { name: HELD_NOTICE })).toBeNull();
    expect(within(notice).queryAllByRole("button")).toEqual([]);
    expect(screen.queryByRole("region", { name: RECONNECT_NOTICE })).toBeNull();
    if (marker !== null) {
      expect(await screen.findAllByText(marker, { exact: false })).not.toHaveLength(0);
    }
    for (const planted of MARKERS) {
      expect(notice.textContent).not.toContain(planted);
    }
  });

  it("contrast: the same rep with the status 'linked' sees no held notice", async () => {
    const { calls } = open("/", linkState("linked"));

    expect(await screen.findByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    await waitFor(() => {
      expect(statusReads(calls)).toBeGreaterThan(0);
    });
    expect(await screen.findAllByText(ACTION_MARKER)).not.toHaveLength(0);
    expect(screen.queryByRole("region", { name: HELD_NOTICE })).toBeNull();
  });

  it("contrast: 'access lost' shows the reconnect notice and not the held one", async () => {
    open("/", linkState("access_lost"));

    expect(await screen.findByRole("region", { name: RECONNECT_NOTICE })).toBeVisible();
    expect(screen.queryByRole("region", { name: HELD_NOTICE })).toBeNull();
  });

  it("the link screen reads a held link as linked but not written to, and offers relink and unlink", async () => {
    open("/kalendarz-google", linkState("held"));

    expect(await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" })).toBeVisible();
    const main = screen.getByRole("main");
    expect(
      await within(main).findByText("Połączono, ale wizyty nie są zapisywane w kalendarzu"),
    ).toBeVisible();
    expect(within(main).getByRole("button", { name: "Połącz ponownie" })).toBeVisible();
    expect(within(main).getByRole("button", { name: "Rozłącz" })).toBeVisible();
    expect(within(main).queryByRole("alert")).toBeNull();
  });

  it("a completion answered 'held' is a stored link, not a failure, and the held notice follows", async () => {
    // The server reads "held" only once the completion has stored the link.
    let stored = false;
    const status = () => Promise.resolve(linkState(stored ? "held" : "not_linked"));
    const complete = () => {
      stored = true;
      return Promise.resolve(linkState("held"));
    };
    open(CALLBACK_HREF, status, { routes: { [`POST ${LINK_COMPLETE_URL}`]: complete } });

    expect(await screen.findByText("Kalendarz Google został połączony.")).toBeVisible();
    expect(screen.queryByText("Nie udało się połączyć Kalendarza Google.")).toBeNull();
    expect(await screen.findByRole("region", { name: HELD_NOTICE })).toBeVisible();
  });
});
