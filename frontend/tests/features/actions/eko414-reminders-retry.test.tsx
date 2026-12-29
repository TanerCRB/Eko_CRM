import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import { action } from "../../support/actions-http";
import {
  inOrder,
  linkState,
  openApp,
  problem,
  REMINDERS_URL,
  type CalendarReply,
} from "../../support/calendar-link-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-14 (#322, decision D11 of 2026-12-21): a failed reminders read offers a retry, on the
// landing screen and in My day's column; one press is one read, and nothing is read without it.
// Synthetic values only (ADR-0005).
inDeviceZone();

const LOAD_FAILED = "Nie udało się wczytać przypomnień.";
const RETRY = "Spróbuj ponownie";
const PLACES = [
  ["/", "Przypomnienia"],
  ["/moj-dzien", "Sprawy do załatwienia"],
] as const;
const FAILED = problem(503, "temporarily unavailable");
const DUE: CalendarReply = {
  status: 200,
  body: { count: 1, items: [action({ description: "Zadzwonić do sołtysa" })] },
};

let unmount: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  unmount?.();
  unmount = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(path: string, answers: () => Promise<CalendarReply>) {
  const app = openApp(path, linkState("not_linked"), {
    routes: { [`GET ${REMINDERS_URL}`]: answers },
  });
  unmount = app.unmount;
  return {
    reads: () => app.calls.filter((call) => call.url === REMINDERS_URL).length,
    user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) }),
  };
}

// Fails until `recover` is called, whatever number of reads the mount takes.
function failing() {
  let answer: CalendarReply = FAILED;
  return {
    answers: () => Promise.resolve(answer),
    recover: () => {
      answer = DUE;
    },
  };
}

async function count(): Promise<string | null> {
  const navigation = await screen.findByRole("navigation", { name: "Nawigacja główna" });
  const link = within(navigation).getByRole("link", { name: "Zadania" });
  return within(link).queryByText(/^\d+$/)?.textContent ?? null;
}

describe("#322: a failed reminders read can be retried", () => {
  it.each(PLACES)("on %s one press is one read, and the list and the count come back", async (path, name) => {
    const server = failing();
    const { reads, user } = open(path, server.answers);
    const area = await screen.findByRole("region", { name });
    await within(area).findByText(LOAD_FAILED);
    const before = reads();
    server.recover();

    await user.click(within(area).getByRole("button", { name: RETRY }));

    expect(await within(area).findByRole("article", { name: "Zadzwonić do sołtysa" })).toBeVisible();
    expect(within(area).queryByText(LOAD_FAILED)).not.toBeInTheDocument();
    expect(await count()).toBe("1");
    expect(reads()).toBe(before + 1);
    // The pressed button is gone; focus stays in the section.
    expect(within(area).getByRole("heading", { level: 2, name })).toHaveFocus();
  });

  it("a retry that fails again offers the retry again", async () => {
    const { user } = open("/", inOrder(FAILED));
    const area = await screen.findByRole("region", { name: "Przypomnienia" });
    await user.click(await within(area).findByRole("button", { name: RETRY }));

    expect(await within(area).findByRole("button", { name: RETRY })).toBeVisible();
    expect(within(area).getByText(LOAD_FAILED)).toBeVisible();
  });

  it("contrast: with no press nothing is read again", async () => {
    const { reads } = open("/", inOrder(FAILED));
    await screen.findByText(LOAD_FAILED);
    const before = reads();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * 60_000);
    });

    expect(reads()).toBe(before);
  });
});
