import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import {
  type CalendarReply,
  type CalendarSource,
  deferredReply,
  problem,
  type SentRequest,
} from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  decisionUrl,
  openPrompted,
  PROMPT,
  promptReads,
  RESCHEDULE,
  writes,
} from "../../support/decision-http";
import { FARM, ORCHARD, visit, VISITS_URL } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04 K-02 and K-03, SPA halves (VIS-11; gate 1 Q-A1 A, Q-A6 A): rescheduling from the
// prompt takes a Warsaw date and time in the EKO-4-02 time entry and sends the reschedule decision
// once; cancelling for good sends the cancel decision once, with no body. Either way the prompt
// for that visit goes and the next one, if any, is prompted. Neither ever calls the VIS-10
// reschedule or cancel. Each refusal (409 `not awaiting decision`, 409 `restore it first`, 403,
// 404) is shown and the prompt read is asked again. The device is in New York.
inDeviceZone();

const V = visit("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z", "awaiting_decision", ORCHARD);
const LATER = visit("2026-12-02T13:00:00Z", "2026-12-02T14:00:00Z", "awaiting_decision", FARM);
const RESCHEDULED: Visit = {
  ...V,
  starts_at: "2026-12-09T09:00:00Z",
  ends_at: "2026-12-09T10:30:00Z",
  state: "planned",
  moved: true,
};
const CANCELLED: Visit = { ...V, state: "cancelled" };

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

// The server's Awaiting-decision visits, which a decision the stub accepts takes away.
function server(initial: Visit[]) {
  let waiting = initial;
  return {
    prompt: () => Promise.resolve(awaiting(...waiting)),
    accept: (reply: CalendarReply) => () => {
      waiting = waiting.filter((item) => item.id !== V.id);
      return Promise.resolve(reply);
    },
    decideElsewhere: () => {
      waiting = waiting.filter((item) => item.id !== V.id);
    },
  };
}

function open(prompt: CalendarSource, routes: Record<string, CalendarSource>) {
  const app = openPrompted("/", prompt, { routes });
  close = app.unmount;
  return { ...app, user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) }) };
}

async function promptRegion(): Promise<HTMLElement> {
  return screen.findByRole("region", { name: PROMPT });
}

async function retype(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, value: string) {
  await user.clear(field);
  await user.type(field, value);
}

async function openReschedule(user: ReturnType<typeof userEvent.setup>): Promise<HTMLElement> {
  await user.click(within(await promptRegion()).getByRole("button", { name: RESCHEDULE }));
  return screen.findByRole("dialog", { name: "Przełóż wizytę" });
}

async function typeNewTimes(user: ReturnType<typeof userEvent.setup>, dialog: HTMLElement) {
  await retype(user, within(dialog).getByLabelText(/^Data rozpoczęcia/), "2026-12-09");
  await retype(user, within(dialog).getByLabelText(/^Godzina rozpoczęcia/), "10:00");
  await retype(user, within(dialog).getByLabelText(/^Data zakończenia/), "2026-12-09");
  await retype(user, within(dialog).getByLabelText(/^Godzina zakończenia/), "11:30");
}

function vis10Calls(calls: readonly SentRequest[]): SentRequest[] {
  return calls.filter(
    (call) =>
      call.url === `${VISITS_URL}/${V.id}/reschedule` ||
      call.url === `${VISITS_URL}/${V.id}/cancel` ||
      (call.method === "PUT" && call.url === `${VISITS_URL}/${V.id}`),
  );
}

describe("K-02 (SPA): reschedule from the prompt", () => {
  it("starts from the stored Warsaw times, sends what was typed once, and the prompt goes", async () => {
    const backend = server([V]);
    const held = deferredReply();
    const { calls, user } = open(backend.prompt, {
      [`POST ${decisionUrl(V.id, "reschedule")}`]: () => {
        backend.decideElsewhere();
        return held.promise;
      },
    });

    const dialog = await openReschedule(user);
    expect(within(dialog).getByText(ORCHARD.name)).toBeVisible();
    expect(within(dialog).getByLabelText(/^Data rozpoczęcia/)).toHaveValue("2026-12-02");
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("10:00");
    expect(within(dialog).getByLabelText(/^Godzina zakończenia/)).toHaveValue("11:00");
    await typeNewTimes(user, dialog);
    const save = within(dialog).getByRole("button", { name: "Przełóż wizytę" });
    await user.dblClick(save);
    await user.click(save);
    held.resolve({ status: 200, body: RESCHEDULED });

    await waitFor(() => {
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(writes(calls)).toEqual([
      expect.objectContaining({
        method: "POST",
        url: decisionUrl(V.id, "reschedule"),
        body: { start: { date: "2026-12-09", time: "10:00" }, end: { date: "2026-12-09", time: "11:30" } },
      }),
    ]);
    expect(vis10Calls(calls)).toEqual([]);
  });

  it("the next visit is prompted once the first is decided", async () => {
    const backend = server([V, LATER]);
    const { user } = open(backend.prompt, {
      [`POST ${decisionUrl(V.id, "reschedule")}`]: backend.accept({ status: 200, body: RESCHEDULED }),
    });

    expect(within(await promptRegion()).getByText(ORCHARD.name)).toBeVisible();
    const dialog = await openReschedule(user);
    await typeNewTimes(user, dialog);
    await user.click(within(dialog).getByRole("button", { name: "Przełóż wizytę" }));

    await waitFor(() => {
      expect(within(screen.getByRole("region", { name: PROMPT })).getByText(FARM.name)).toBeVisible();
    });
    expect(screen.queryByText(ORCHARD.name)).toBeNull();
  });

  it("a 422 is shown at the field it names, the typed values kept, the visit still prompted", async () => {
    const backend = server([V]);
    const { calls, user } = open(backend.prompt, {
      [`POST ${decisionUrl(V.id, "reschedule")}`]: {
        status: 422,
        body: { detail: [{ type: "value_error", loc: ["body", "end"], msg: "fixed text" }] },
      },
    });

    const dialog = await openReschedule(user);
    await typeNewTimes(user, dialog);
    await user.click(within(dialog).getByRole("button", { name: "Przełóż wizytę" }));

    expect(await within(dialog).findByText("Koniec wizyty musi być później niż jej początek.")).toBeVisible();
    expect(within(dialog).getByLabelText(/^Godzina zakończenia/)).toHaveValue("11:30");
    expect(writes(calls)).toHaveLength(1);
    expect(within(await promptRegion()).getByText(ORCHARD.name)).toBeInTheDocument();
  });

  it.each([
    ["409 restore it first", problem(409, "restore it first"), "Klient tej wizyty jest zarchiwizowany. Przywróć go, aby zmienić termin wizyty."],
    ["409 not awaiting decision", problem(409, "not awaiting decision"), "Ta wizyta nie czeka już na decyzję."],
    ["403", problem(403, "not permitted"), "Twoje konto nie może zmieniać wizyt."],
    ["404", problem(404, "not found"), "Nie znaleziono tej wizyty wśród Twoich wizyt."],
  ])("%s is shown in the dialog and the prompt read is asked again", async (_name, reply, text) => {
    const backend = server([V]);
    const { calls, user } = open(backend.prompt, {
      [`POST ${decisionUrl(V.id, "reschedule")}`]: reply,
    });

    const dialog = await openReschedule(user);
    await typeNewTimes(user, dialog);
    const reads = promptReads(calls);
    await user.click(within(dialog).getByRole("button", { name: "Przełóż wizytę" }));

    expect(await within(dialog).findByRole("alert")).toHaveTextContent(text);
    await waitFor(() => {
      expect(promptReads(calls)).toBeGreaterThan(reads);
    });
    expect(writes(calls)).toHaveLength(1);
    expect(vis10Calls(calls)).toEqual([]);
  });
});

describe("K-03 (SPA): cancel for good from the prompt", () => {
  it("sends the cancel decision once, with no body, and the prompt goes", async () => {
    const backend = server([V]);
    const held = deferredReply();
    const { calls, user } = open(backend.prompt, {
      [`POST ${decisionUrl(V.id, "cancel")}`]: () => {
        backend.decideElsewhere();
        return held.promise;
      },
    });

    const cancel = within(await promptRegion()).getByRole("button", { name: CANCEL_FOR_GOOD });
    await user.dblClick(cancel);
    await user.click(cancel);
    held.resolve({ status: 200, body: CANCELLED });

    await waitFor(() => {
      expect(screen.queryByRole("region", { name: PROMPT })).toBeNull();
    });
    expect(writes(calls)).toEqual([
      expect.objectContaining({ method: "POST", url: decisionUrl(V.id, "cancel"), body: undefined }),
    ]);
    expect(vis10Calls(calls)).toEqual([]);
  });

  it("a visit decided elsewhere: 409 not awaiting decision is shown, the read asked again, the prompt gone", async () => {
    const backend = server([V]);
    const { calls, user } = open(backend.prompt, {
      [`POST ${decisionUrl(V.id, "cancel")}`]: () => {
        backend.decideElsewhere();
        return Promise.resolve(problem(409, "not awaiting decision"));
      },
    });

    await user.click(within(await promptRegion()).getByRole("button", { name: CANCEL_FOR_GOOD }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Ta wizyta nie czeka już na decyzję.");
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: CANCEL_FOR_GOOD })).toBeNull();
    });
    expect(screen.queryByText(ORCHARD.name)).toBeNull();
    expect(writes(calls)).toHaveLength(1);
  });

  it.each([
    ["403", problem(403, "not permitted"), "Twoje konto nie może zmieniać wizyt."],
    ["404", problem(404, "not found"), "Nie znaleziono tej wizyty wśród Twoich wizyt."],
    ["500", problem(500, "internal"), "Nie udało się zapisać zmiany. Spróbuj ponownie."],
  ])("%s is shown with the visit still prompted, and the read asked again", async (_name, reply, text) => {
    const backend = server([V]);
    const { calls, user } = open(backend.prompt, { [`POST ${decisionUrl(V.id, "cancel")}`]: reply });

    const prompt = await promptRegion();
    const reads = promptReads(calls);
    await user.click(within(prompt).getByRole("button", { name: CANCEL_FOR_GOOD }));

    expect(await within(prompt).findByRole("alert")).toHaveTextContent(text);
    await waitFor(() => {
      expect(promptReads(calls)).toBeGreaterThan(reads);
    });
    expect(within(await promptRegion()).getByText(ORCHARD.name)).toBeVisible();
    expect(writes(calls)).toHaveLength(1);
  });
});
