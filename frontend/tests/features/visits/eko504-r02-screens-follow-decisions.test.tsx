import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import {
  type CalendarReply,
  type CalendarSource,
  type SentRequest,
  VISITS_PERIOD_URL,
} from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  DECISION_BADGE,
  decisionUrl,
  openPrompted,
  PROMPT,
  promptReads,
  promptReadSettled,
  RESCHEDULE,
} from "../../support/decision-http";
import { ORCHARD, visit, VISITS_URL } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04, Reviewer R-02 (C-18: fixed in the task): a decision taken in the shell prompt reaches
// the visit screen open under it without a navigation, and a VIS-10 change on the visit screen
// makes the prompt read again. The server stays the only source: each side reads again, nothing
// is patched locally. The device is in New York; "now" is 3 Dec 2026, 12:00 UTC.
inDeviceZone();

// Later on the frozen "today", so it is in My day's agenda, the Wizyty week and its own view.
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

// One visit on a stub server: what every visit read answers, and the prompt read listing it while
// it is in Awaiting decision. `shown` is what the visit reads answer before any write.
function serverWith(shown: Visit) {
  let current = shown;
  let prompted = true;
  const one = (item: Visit): Promise<CalendarReply> => Promise.resolve({ status: 200, body: item });
  // The list shape is the prompt read's: `{ items: Visit[] }`.
  const list = (): Promise<CalendarReply> => Promise.resolve(awaiting(current));
  const decide = (after: Visit) => () => {
    current = after;
    prompted = false;
    return one(after);
  };
  const routes: Record<string, CalendarSource> = {
    [`GET ${VISITS_PERIOD_URL}`]: list,
    [`GET ${VISITS_URL}`]: list,
    [`GET ${VISITS_URL}/${V.id}`]: () => one(current),
    [`GET ${VISITS_URL}/${V.id}/notes`]: { status: 200, raw: JSON.stringify({ items: [] }) },
    [`POST ${decisionUrl(V.id, "reschedule")}`]: decide(RESCHEDULED),
    [`POST ${decisionUrl(V.id, "cancel")}`]: decide(CANCELLED),
    [`POST ${VISITS_URL}/${V.id}/cancel`]: decide(CANCELLED),
  };
  return {
    routes,
    prompt: () => Promise.resolve(prompted ? awaiting(V) : awaiting()),
  };
}

function open(href: string, shown: Visit = V) {
  const backend = serverWith(shown);
  const app = openPrompted(href, backend.prompt, { routes: backend.routes });
  close = app.unmount;
  return { ...app, user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) }) };
}

function reads(calls: readonly SentRequest[], url: string): number {
  return calls.filter((call) => call.method === "GET" && call.url.split("?")[0] === url).length;
}

async function promptRegion(): Promise<HTMLElement> {
  return screen.findByRole("region", { name: PROMPT });
}

async function rescheduleFromPrompt(user: ReturnType<typeof userEvent.setup>) {
  await user.click(within(await promptRegion()).getByRole("button", { name: RESCHEDULE }));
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
}

async function cancelFromPrompt(user: ReturnType<typeof userEvent.setup>) {
  await user.click(within(await promptRegion()).getByRole("button", { name: CANCEL_FOR_GOOD }));
  const dialog = await screen.findByRole("dialog", { name: CONFIRM_TITLE });
  await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
}

function main(): HTMLElement {
  return screen.getByRole("main");
}

// The page's main region is asked for on every try: the shell under the session gate replaces it.
async function shown(text: string) {
  await waitFor(() => {
    expect(within(main()).getByText(text)).toBeVisible();
  });
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 30));
  });
}

describe("R-02: a decision in the prompt reaches the open visit screen without a navigation", () => {
  it("on /wizyty a reschedule from the prompt reads the week again once: badge gone, Moved shown", async () => {
    const { calls, user } = open("/wizyty");
    await shown(DECISION_BADGE);
    await promptRegion();
    await settle();
    const before = reads(calls, VISITS_PERIOD_URL);

    await rescheduleFromPrompt(user);

    await shown("Przełożona");
    expect(within(main()).queryByText(DECISION_BADGE)).toBeNull();
    expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    await settle();
    expect(reads(calls, VISITS_PERIOD_URL)).toBe(before + 1);
    expect(window.location.pathname).toBe("/wizyty");
  });

  it("on /wizyty a cancel for good from the prompt shows the visit Cancelled", async () => {
    const { user } = open("/wizyty");
    await shown(DECISION_BADGE);

    await cancelFromPrompt(user);

    await shown("Odwołana");
    expect(within(main()).queryByText(DECISION_BADGE)).toBeNull();
  });

  it("on the visit's own view a reschedule from the prompt shows the new date and the Moved flag", async () => {
    const { user } = open(`/wizyty/${V.id}`);
    await shown(DECISION_BADGE);

    await rescheduleFromPrompt(user);

    await shown("Przełożona");
    expect(within(main()).getByText(/4 grudnia 2026/)).toBeVisible();
    expect(within(main()).queryByText(DECISION_BADGE)).toBeNull();
  });

  it("on the visit's own view a cancel for good from the prompt shows the visit Cancelled", async () => {
    const { user } = open(`/wizyty/${V.id}`);
    await shown(DECISION_BADGE);

    await cancelFromPrompt(user);

    await shown("Odwołana");
    expect(within(main()).queryByText(DECISION_BADGE)).toBeNull();
  });

  it("on My day a cancel for good from the prompt shows the visit Cancelled in the agenda", async () => {
    const { user } = open("/moj-dzien");
    await shown(DECISION_BADGE);

    await cancelFromPrompt(user);

    await shown("Odwołana");
    expect(within(main()).queryByText(DECISION_BADGE)).toBeNull();
  });

  it("postponing reads no visit screen again", async () => {
    const { calls, user } = open("/wizyty");
    await shown(DECISION_BADGE);
    await promptRegion();
    await settle();
    const before = reads(calls, VISITS_PERIOD_URL);

    await user.click(within(await promptRegion()).getByRole("button", { name: "Zdecyduję później" }));
    await settle();

    expect(reads(calls, VISITS_PERIOD_URL)).toBe(before);
    expect(within(main()).getByText(DECISION_BADGE)).toBeVisible();
  });
});

describe("R-02, the reverse: a VIS-10 change on the visit screen makes the prompt read again", () => {
  it("a VIS-10 cancel on a visit the prompt still holds drops it from the prompt without a navigation", async () => {
    // The view's copy is older than the prompt's: still Planned, so it offers the VIS-10 cancel.
    const { calls, user } = open(`/wizyty/${V.id}`, { ...V, state: "planned" });
    expect(within(await promptRegion()).getByText(ORCHARD.name)).toBeVisible();
    await promptReadSettled(calls);
    const before = promptReads(calls);

    await user.click(within(main()).getByRole("button", { name: /^Usuń wizytę/ }));
    const dialog = await screen.findByRole("dialog", { name: "Usunąć wizytę?" });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));

    await shown("Odwołana");
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    });
    expect(promptReads(calls)).toBe(before + 1);
    expect(window.location.pathname).toBe(`/wizyty/${V.id}`);
  });
});
