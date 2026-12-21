import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import {
  type CalendarReply,
  type CalendarSource,
  problem,
  type SentRequest,
  VISITS_PERIOD_URL,
} from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  decisionUrl,
  openPrompted,
  PROMPT,
  promptReads,
  promptReadSettled,
  RESCHEDULE,
} from "../../support/decision-http";
import { ORCHARD, visit, VISITS_URL } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04, assumption A-11, QA: only an ACCEPTED decision from the decision prompt refreshes the
// visit screens; a REFUSED decision (here 409 `not awaiting decision`) reads the prompt again and
// nothing else. Contrast (one element: the answer): an accepted decision reads the screen once
// more. Run on the week and on the visit's own view, for cancel for good and for reschedule.
// The device is in New York; "now" is 3 Dec 2026, 12:00 UTC.
inDeviceZone();

const V = visit("2026-12-03T14:00:00Z", "2026-12-03T15:00:00Z", "awaiting_decision", ORCHARD);
const RESCHEDULED: Visit = {
  ...V,
  starts_at: "2026-12-04T09:00:00Z",
  ends_at: "2026-12-04T10:00:00Z",
  state: "planned",
  moved: true,
};
const CANCELLED: Visit = { ...V, state: "cancelled" };
const CONFIRM_TITLE = "Odwołać wizytę na dobre?";
const NOT_AWAITING = "Ta wizyta nie czeka już na decyzję.";

type Choice = "cancel" | "reschedule";
type Answer = "refused" | "accepted";

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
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

// One visit on a stub server. The refused answer changes nothing on the server; the accepted one
// stops listing the visit as awaiting a decision.
function open(href: string, choice: Choice, answer: Answer) {
  let current: Visit = V;
  let prompted = true;
  const one = (item: Visit): Promise<CalendarReply> => Promise.resolve({ status: 200, body: item });
  const list = (): Promise<CalendarReply> => Promise.resolve(awaiting(current));
  const decide = (after: Visit) => (): Promise<CalendarReply> => {
    if (answer === "refused") {
      return Promise.resolve(problem(409, "not awaiting decision"));
    }
    current = after;
    prompted = false;
    return one(after);
  };
  const routes: Record<string, CalendarSource> = {
    [`GET ${VISITS_PERIOD_URL}`]: list,
    [`GET ${VISITS_URL}`]: list,
    [`GET ${VISITS_URL}/${V.id}`]: () => one(current),
    [`GET ${VISITS_URL}/${V.id}/notes`]: { status: 200, raw: JSON.stringify({ items: [] }) },
    [`POST ${decisionUrl(V.id, choice)}`]: decide(choice === "cancel" ? CANCELLED : RESCHEDULED),
  };
  const app = openPrompted(href, () => Promise.resolve(prompted ? awaiting(V) : awaiting()), {
    routes,
  });
  close = app.unmount;
  return { ...app, user: userEvent.setup() };
}

function reads(calls: readonly SentRequest[], url: string): number {
  return calls.filter((call) => call.method === "GET" && call.url.split("?")[0] === url).length;
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 30));
  });
}

// Confirms the decision from the prompt; returns the element that carries a refusal's alert.
async function decideFromPrompt(
  user: ReturnType<typeof userEvent.setup>,
  choice: Choice,
): Promise<HTMLElement> {
  const region = await screen.findByRole("region", { name: PROMPT });
  if (choice === "cancel") {
    await user.click(within(region).getByRole("button", { name: CANCEL_FOR_GOOD }));
    const dialog = await screen.findByRole("dialog", { name: CONFIRM_TITLE });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
    return document.body;
  }
  await user.click(within(region).getByRole("button", { name: RESCHEDULE }));
  const dialog = await screen.findByRole("dialog", { name: "Przełóż wizytę" });
  const retype = async (label: RegExp, value: string) => {
    const field = within(dialog).getByLabelText(label);
    await user.clear(field);
    await user.type(field, value);
  };
  await retype(/^Data rozpoczęcia/, "2026-12-04");
  await retype(/^Godzina rozpoczęcia/, "10:00");
  await retype(/^Data zakończenia/, "2026-12-04");
  await retype(/^Godzina zakończenia/, "11:00");
  await user.click(within(dialog).getByRole("button", { name: "Przełóż wizytę" }));
  return dialog;
}

const SCREENS: [string, string, (calls: readonly SentRequest[]) => number][] = [
  ["/wizyty", "/wizyty", (calls) => reads(calls, VISITS_PERIOD_URL)],
  [`/wizyty/${V.id}`, "the visit's own view", (calls) => reads(calls, `${VISITS_URL}/${V.id}`)],
];
const CHOICES: [string, Choice][] = [
  ["cancel for good", "cancel"],
  ["reschedule", "reschedule"],
];

describe.each(SCREENS)("A-11 on %s (%s)", (href, _name, screenReads) => {
  describe.each(CHOICES)("%s from the prompt", (_label, choice) => {
    it("a refused decision (409 not awaiting decision) reads the prompt again and the screen not at all", async () => {
      const { calls, user } = open(href, choice, "refused");
      await screen.findByRole("region", { name: PROMPT });
      await promptReadSettled(calls);
      await settle();
      const screenBefore = screenReads(calls);
      const promptBefore = promptReads(calls);

      const where = await decideFromPrompt(user, choice);

      expect(await within(where).findByRole("alert")).toHaveTextContent(NOT_AWAITING);
      await waitFor(() => {
        expect(promptReads(calls)).toBe(promptBefore + 1);
      });
      // The prompt re-read and any screen re-read are triggered in the same commit; let that
      // re-read answer and render before counting, so a late screen read cannot hide behind it.
      await promptReadSettled(calls, promptBefore + 1);
      await settle();
      expect(screenReads(calls)).toBe(screenBefore);
    });

    it("contrast: an accepted decision reads the screen once more", async () => {
      const { calls, user } = open(href, choice, "accepted");
      await screen.findByRole("region", { name: PROMPT });
      await promptReadSettled(calls);
      await settle();
      const screenBefore = screenReads(calls);

      await decideFromPrompt(user, choice);

      await waitFor(() => {
        expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
      });
      await settle();
      expect(screenReads(calls)).toBe(screenBefore + 1);
    });
  });
});
