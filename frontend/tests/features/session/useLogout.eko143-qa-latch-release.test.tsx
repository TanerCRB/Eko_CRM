import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  CUSTOMERS_KEY,
  expired,
  held,
  LOGOUT_FAILED_TEXT,
  LOGOUT_KEY,
  loggedOut,
  logoutButton,
  openShell,
  settle,
  untilParked,
  usualAnswer,
  type OpenShell,
  type ShellReply,
} from "../../support/logout-race";
import { inDeviceZone } from "../../support/zone";

// EKO-1-43 QA: the logout latch is released by every way a logout can fail, not only by a 503.
// Each failed-logout case below differs from the K-02 contrast at the end in one element only:
// the logout POST's answer. A latch left set by any of these failures would silently drop every
// later expired-session 401 on that page (K-05 / G-3 A) until the user reloads it.
inDeviceZone();

let shell: OpenShell | undefined;

afterEach(() => {
  shell?.unmount();
  shell = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const listAnswer = usualAnswer(CUSTOMERS_KEY);
const OWN_PAGE_LOGIN = "/api/auth/login?return_to=%2Fklienci%3Fx%3D1";

const FAILURES: [string, ShellReply][] = [
  ["the network failing (fetch rejects)", "network-error"],
  ["a 500", { status: 500, body: { detail: "internal error" } }],
  ["a 200 whose body is not the logged-out answer", { status: 200, raw: '{"status":"still_here"}' }],
];

async function logoutAnsweredWith(logoutReply: ShellReply): Promise<{ page: OpenShell; answer401: () => void }> {
  const shellRequest = held(1, listAnswer);
  const page = await openShell("/klienci?x=1", {
    [CUSTOMERS_KEY]: shellRequest.source,
    [LOGOUT_KEY]: logoutReply,
  });
  shell = page;
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
  await untilParked(shellRequest);

  const user = userEvent.setup({ delay: null });
  await user.click(logoutButton());
  return {
    page,
    answer401: () => {
      shellRequest.answer(expired);
    },
  };
}

describe("QA K-05 / G-3 A: every failed logout releases the latch", () => {
  it.each(FAILURES)("after %s, a later 401 starts exactly one login carrying the user's own page", async (_how, reply) => {
    const { page, answer401 } = await logoutAnsweredWith(reply);
    expect(await screen.findByText(LOGOUT_FAILED_TEXT)).toBeInTheDocument();
    await settle();
    expect(page.navigations()).toEqual([]);

    answer401();
    await settle();

    expect(page.navigations()).toEqual([OWN_PAGE_LOGIN]);
  });

  it("contrast: after a successful logout the same 401 starts no login and only '/' is loaded", async () => {
    const { page, answer401 } = await logoutAnsweredWith(loggedOut);
    await settle();
    expect(page.navigations()).toEqual(["/"]);

    answer401();
    await settle();

    expect(page.navigations()).toEqual(["/"]);
  });
});

// K-02 edge "the logout POST itself answering 401 (alreadyLoggedOut) while another request also
// gets 401", in the order the developer's edge test does not place: the shell's 401 arrives after
// the logout's 401 answer, when "/" has been asked for but (in a browser) not yet committed. The
// already-logged-out answer ends in the load of "/" like a successful logout, so the latch must
// stay set for it as well.
describe("QA K-02 edge: a 401 arriving after the logout POST answered 401 (already logged out)", () => {
  it("starts no login; only '/' is loaded", async () => {
    const { page, answer401 } = await logoutAnsweredWith(expired);
    await settle();
    expect(page.navigations()).toEqual(["/"]);

    answer401();
    await settle();

    expect(page.navigations()).toEqual(["/"]);
  });
});
