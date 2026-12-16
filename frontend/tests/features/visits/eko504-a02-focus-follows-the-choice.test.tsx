import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import type { CalendarSource } from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  decisionUrl,
  openPrompted,
  POSTPONE,
  PROMPT,
  RESCHEDULE,
} from "../../support/decision-http";
import { FARM, ORCHARD, visit } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04 assumption A-02 (accessibility checklist: focus is managed on dialogs and route
// changes): a choice made in the prompt never leaves focus on a button that is gone. With another
// visit to prompt, focus goes to the prompt's title; with none, to the page's main region.
inDeviceZone();

const V = visit("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z", "awaiting_decision", ORCHARD);
const LATER = visit("2026-12-02T13:00:00Z", "2026-12-02T14:00:00Z", "awaiting_decision", FARM);
const CANCELLED: Visit = { ...V, state: "cancelled" };
const RESCHEDULED: Visit = { ...V, state: "planned", moved: true };

let close: (() => void) | undefined;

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

function open(waiting: Visit[], routes: Record<string, CalendarSource> = {}) {
  let left = waiting;
  const decide = (reply: CalendarSource) => () => {
    left = left.filter((item) => item.id !== V.id);
    return typeof reply === "function" ? reply() : Promise.resolve(reply);
  };
  const app = openPrompted("/", () => Promise.resolve(awaiting(...left)), {
    routes: {
      [`POST ${decisionUrl(V.id, "cancel")}`]: decide({ status: 200, body: CANCELLED }),
      [`POST ${decisionUrl(V.id, "reschedule")}`]: decide({ status: 200, body: RESCHEDULED }),
      ...routes,
    },
  });
  close = app.unmount;
  return userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
}

async function choose(user: ReturnType<typeof userEvent.setup>, name: string) {
  const prompt = await screen.findByRole("region", { name: PROMPT });
  expect(within(prompt).getByText(ORCHARD.name)).toBeVisible();
  await user.click(within(prompt).getByRole("button", { name }));
  // Gate-2 amendment under K-03 (C-17): cancel for good is sent only once confirmed.
  if (name === CANCEL_FOR_GOOD) {
    const dialog = await screen.findByRole("dialog", { name: "Odwołać wizytę na dobre?" });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
  }
}

describe("A-02: focus follows a choice made in the prompt", () => {
  it.each([POSTPONE, CANCEL_FOR_GOOD])("%s with another visit waiting: focus on the next prompt's title", async (name) => {
    const user = open([V, LATER]);

    await choose(user, name);

    await waitFor(() => {
      expect(within(screen.getByRole("region", { name: PROMPT })).getByText(FARM.name)).toBeVisible();
    });
    await waitFor(() => {
      expect(document.activeElement).toHaveTextContent(PROMPT);
    });
  });

  it.each([POSTPONE, CANCEL_FOR_GOOD])("%s on the only visit: focus on the page", async (name) => {
    const user = open([V]);

    await choose(user, name);

    await waitFor(() => {
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    });
    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole("main"));
    });
  });

  it("a reschedule on the only visit: focus on the page once the dialog closes", async () => {
    const user = open([V]);

    await choose(user, RESCHEDULE);
    const dialog = await screen.findByRole("dialog", { name: "Przełóż wizytę" });
    await user.click(within(dialog).getByRole("button", { name: "Przełóż wizytę" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(document.activeElement).toBe(screen.getByRole("main"));
    });
  });
});
