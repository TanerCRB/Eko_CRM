import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import { type CalendarReply, problem } from "../../support/calendar-link-http";
import {
  awaiting,
  openPrompted,
  PROMPT,
  promptReads,
  promptReadSettled,
  visitView,
} from "../../support/decision-http";
import { ORCHARD, visit, VISITS_URL } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04, Reviewer R-02, the reverse direction, QA: a VIS-10 change refused because the visit
// differs from the screen (here 409 `visit cancelled`) makes the prompt read again, as a success
// does (the developer's assumption A-12, which had no test). Contrast (one element: the answer):
// a plain failure (500) leaves the screen as it is and reads no prompt again. The visit's own view
// holds an older, Planned copy, so it offers the VIS-10 cancel, while the prompt holds the visit in
// Awaiting decision. The device is in New York.
inDeviceZone();

const V = visit("2026-12-03T14:00:00Z", "2026-12-03T15:00:00Z", "awaiting_decision", ORCHARD);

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

function open(answer: CalendarReply) {
  const app = openPrompted(`/wizyty/${V.id}`, () => Promise.resolve(awaiting(V)), {
    routes: {
      ...visitView({ ...V, state: "planned" }),
      [`POST ${VISITS_URL}/${V.id}/cancel`]: answer,
    },
  });
  close = app.unmount;
  return { ...app, user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) }) };
}

async function cancelThroughVis10(user: ReturnType<typeof userEvent.setup>) {
  await user.click(within(screen.getByRole("main")).getByRole("button", { name: /^Usuń wizytę/ }));
  const dialog = await screen.findByRole("dialog", { name: "Usunąć wizytę?" });
  await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
  await screen.findByRole("alert");
  await act(async () => {
    await new Promise((done) => setTimeout(done, 60));
  });
}

describe("R-02 reverse (QA): a VIS-10 refusal that says the visit differs reads the prompt again", () => {
  it("409 visit cancelled: the prompt read is asked once more, without a navigation", async () => {
    const { calls, user } = open(problem(409, "visit cancelled"));
    await screen.findByRole("region", { name: PROMPT });
    await promptReadSettled(calls);
    const before = promptReads(calls);

    await cancelThroughVis10(user);

    await waitFor(() => {
      expect(promptReads(calls)).toBe(before + 1);
    });
    expect(window.location.pathname).toBe(`/wizyty/${V.id}`);
  });

  it("contrast: a 500 reads no prompt again", async () => {
    const { calls, user } = open(problem(500, "internal"));
    await screen.findByRole("region", { name: PROMPT });
    await promptReadSettled(calls);
    const before = promptReads(calls);

    await cancelThroughVis10(user);

    expect(promptReads(calls)).toBe(before);
  });
});
