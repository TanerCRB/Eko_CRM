import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import {
  CUSTOMERS_KEY,
  expired,
  held,
  LOGOUT_FAILED_TEXT,
  LOGOUT_KEY,
  loggedOut,
  logoutButton,
  logoutUnavailable,
  openShell,
  settle,
  untilParked,
  usualAnswer,
  type OpenShell,
  type ShellReply,
} from "../../support/logout-race";
import { inDeviceZone } from "../../support/zone";

// EKO-1-43 R-01: Back can restore the page a successful logout left from the back/forward cache,
// with the previous user's screen and the logout latch still in memory. That page must be loaded
// as "/" again, so no per-user state survives and the gate starts a fresh login.
inDeviceZone();

let shell: OpenShell | undefined;
let listening: MockInstance<typeof window.addEventListener>;

beforeEach(() => {
  listening = vi.spyOn(window, "addEventListener");
});

afterEach(() => {
  // Each test loads the SPA's modules afresh; a pageshow listener an earlier test's logout left on
  // the shared window would otherwise answer this file's later restores with a real navigation.
  for (const [type, listener] of listening.mock.calls) {
    if (type === "pageshow") {
      window.removeEventListener(type, listener);
    }
  }
  shell?.unmount();
  shell = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function pageShow(persisted: boolean) {
  const event = new Event("pageshow");
  Object.defineProperty(event, "persisted", { value: persisted });
  act(() => {
    window.dispatchEvent(event);
  });
}

async function signedInAt(href: string, logoutReply: ShellReply): Promise<OpenShell> {
  const page = await openShell(href, { [LOGOUT_KEY]: logoutReply });
  shell = page;
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
  return page;
}

async function clickLogout(): Promise<void> {
  const user = userEvent.setup({ delay: null });
  await user.click(logoutButton());
  await settle();
}

describe("R-01: a page restored from the back/forward cache after a successful logout", () => {
  it("is loaded as '/' again", async () => {
    const page = await signedInAt("/klienci?x=1", loggedOut);
    await clickLogout();
    expect(page.navigations()).toEqual(["/"]);

    pageShow(true);

    expect(page.navigations()).toEqual(["/", "/"]);
  });

  it("is loaded as '/' again after the logout POST answered 401 (already logged out)", async () => {
    const page = await signedInAt("/klienci", expired);
    await clickLogout();
    expect(page.navigations()).toEqual(["/"]);

    pageShow(true);

    expect(page.navigations()).toEqual(["/", "/"]);
  });

  it("a later 401 on it still starts no login of its own", async () => {
    const shellRequest = held(1, usualAnswer(CUSTOMERS_KEY));
    const page = await openShell("/klienci", {
      [CUSTOMERS_KEY]: shellRequest.source,
      [LOGOUT_KEY]: loggedOut,
    });
    shell = page;
    await screen.findByRole("navigation", { name: "Nawigacja główna" });
    await untilParked(shellRequest);
    await clickLogout();

    pageShow(true);
    shellRequest.answer(expired);
    await settle();

    expect(page.navigations()).toEqual(["/", "/"]);
  });

  it("contrast: a pageshow that is not a restore loads nothing more", async () => {
    const page = await signedInAt("/klienci", loggedOut);
    await clickLogout();

    pageShow(false);

    expect(page.navigations()).toEqual(["/"]);
  });
});

describe("R-01 contrast: a restored page whose session was not ended by a logout", () => {
  it("without any logout, is left as it is", async () => {
    const page = await signedInAt("/klienci", loggedOut);

    pageShow(true);
    await settle();

    expect(page.navigations()).toEqual([]);
  });

  it("after a failed logout, is left as it is", async () => {
    const page = await signedInAt("/klienci", logoutUnavailable);
    await clickLogout();
    expect(await screen.findByText(LOGOUT_FAILED_TEXT)).toBeInTheDocument();

    pageShow(true);
    await settle();

    expect(page.navigations()).toEqual([]);
  });
});
