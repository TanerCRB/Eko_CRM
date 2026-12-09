import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from "vitest";
import {
  inTurn,
  LOGOUT_FAILED_TEXT,
  LOGOUT_KEY,
  loggedOut,
  logoutButton,
  logoutsSent,
  logoutUnavailable,
  openShell,
  settle,
  type OpenShell,
  type ShellReply,
} from "../../support/logout-race";
import { inDeviceZone } from "../../support/zone";

// EKO-1-43 R-01, QA edges: the restore watch is set up by every logout attempt, so a logout that
// failed and was retried must still answer one back/forward-cache restore with exactly one load
// of "/", and a retry that failed again must leave the restored page as it is.
inDeviceZone();

let shell: OpenShell | undefined;
let listening: MockInstance<typeof window.addEventListener>;

beforeEach(() => {
  listening = vi.spyOn(window, "addEventListener");
});

afterEach(() => {
  // Each test loads the SPA's modules afresh; a pageshow listener left on the shared window by an
  // earlier test's logout would otherwise answer this file's later restores.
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

function restoreFromCache(): void {
  const event = new Event("pageshow");
  Object.defineProperty(event, "persisted", { value: true });
  act(() => {
    window.dispatchEvent(event);
  });
}

async function failThenRetry(retryAnswer: ShellReply): Promise<OpenShell> {
  const page = await openShell("/klienci", {
    [LOGOUT_KEY]: inTurn(logoutUnavailable, retryAnswer),
  });
  shell = page;
  await screen.findByRole("navigation", { name: "Nawigacja główna" });
  const user = userEvent.setup({ delay: null });
  await user.click(logoutButton());
  expect(await screen.findByText(LOGOUT_FAILED_TEXT)).toBeInTheDocument();
  await user.click(logoutButton());
  await waitFor(() => {
    expect(logoutsSent(page.calls)).toBe(2);
  });
  await settle();
  return page;
}

describe("QA R-01 edge: a logout that failed once and was retried", () => {
  it("when the retry succeeds, a restore of the page loads '/' exactly once more", async () => {
    const page = await failThenRetry(loggedOut);
    expect(page.navigations()).toEqual(["/"]);

    restoreFromCache();
    await settle();

    expect(page.navigations()).toEqual(["/", "/"]);
  });

  it("contrast: when the retry fails too, a restore of the page loads nothing", async () => {
    const page = await failThenRetry(logoutUnavailable);
    expect(page.navigations()).toEqual([]);

    restoreFromCache();
    await settle();

    expect(page.navigations()).toEqual([]);
  });
});
