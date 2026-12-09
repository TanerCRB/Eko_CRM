import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { action, statusUrl } from "../../support/actions-http";
import {
  ACTIONS_URL,
  FROZEN_NOW,
  pageData,
  REMINDERS_URL,
  session,
  stubCalendarApp,
  type CalendarSource,
  type SentRequest,
} from "../../support/calendar-link-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 K-06 (a), prohibition: My day's second column changes nothing. It offers no control
// that could change an action, holds exactly one link, and no click anywhere in it sends a write.
// Contrast: the same action on /zadania offers its status control, whose click sends one POST.
// The "no request added" half is the unmodified eko142-k06-no-new-requests test. Synthetic values.
inDeviceZone();

const COLUMN = "Sprawy do załatwienia";
const CONTROLS = ["button", "checkbox", "combobox", "menuitem", "switch", "radio", "textbox"] as const;

const DUE = action({ description: "Zaległe do sprawdzenia", due_date: "2026-11-20", overdue: true });
const TODAY = action({ description: "Na dziś do sprawdzenia", due_date: "2026-12-03", status: "in_progress" });

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Zadania");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(path: string) {
  const routes: Record<string, CalendarSource> = {
    ...pageData(),
    [`GET ${REMINDERS_URL}`]: { status: 200, body: { count: 2, items: [DUE, TODAY] } },
    [`GET ${ACTIONS_URL}`]: { status: 200, body: { items: [DUE] } },
    [`POST ${statusUrl(DUE.id)}`]: { status: 200, body: { ...DUE, status: "done", overdue: false } },
  };
  const stub = stubCalendarApp(routes);
  clockAt(FROZEN_NOW);
  window.history.replaceState(null, "", path);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  render(
    <SessionContext value={session(["rep"])}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  return { ...stub, user };
}

function writes(calls: readonly SentRequest[]): SentRequest[] {
  return calls.filter((call) => call.method !== "GET");
}

async function filledColumn(): Promise<HTMLElement> {
  const region = await screen.findByRole("region", { name: COLUMN });
  await within(region).findAllByRole("article");
  return region;
}

describe("K-06 (a): the column offers no write", () => {
  it("holds no button, checkbox, combobox, menu item, switch, radio or text box, and exactly one link", async () => {
    open("/moj-dzien");
    const region = await filledColumn();

    for (const role of CONTROLS) {
      expect([role, within(region).queryAllByRole(role)]).toEqual([role, []]);
    }
    const links = within(region).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAccessibleName("Wszystkie zadania");
    expect(region.querySelectorAll("input, select, textarea, button, form, [tabindex]")).toHaveLength(0);
  });

  it("clicking every element in the column, the link last, sends no POST, PATCH or DELETE", async () => {
    const { calls, user } = open("/moj-dzien");
    const region = await filledColumn();
    const link = within(region).getByRole("link", { name: "Wszystkie zadania" });
    const everything = Array.from(region.querySelectorAll<HTMLElement>("*")).filter(
      (element) => element !== link && !link.contains(element),
    );

    for (const element of [region, ...everything]) {
      await user.click(element);
    }
    await act(async () => {
      await new Promise((done) => setTimeout(done, 50));
    });
    expect(writes(calls)).toEqual([]);
    expect(window.location.pathname).toBe("/moj-dzien");

    await user.click(link);
    await screen.findByRole("heading", { level: 1, name: "Zadania" });
    expect(writes(calls)).toEqual([]);
  });
});

describe("K-06 (a): contrast — the same action on /zadania", () => {
  it("offers its status control 'Wykonane', and clicking it sends one POST", async () => {
    const { calls, user } = open("/zadania");
    const card = await screen.findByRole("article", { name: DUE.description });
    const done = within(card).getByRole("button", { name: "Wykonane" });

    await user.click(done);
    await screen.findByText("Status zadania zmieniony.");

    expect(writes(calls).map((call) => `${call.method} ${call.url}`)).toEqual([
      `POST ${statusUrl(DUE.id)}`,
    ]);
  });
});
