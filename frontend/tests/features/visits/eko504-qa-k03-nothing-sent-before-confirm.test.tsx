import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { deferredReply } from "../../support/calendar-link-http";
import {
  awaiting,
  CANCEL_FOR_GOOD,
  decisionUrl,
  openPrompted,
  PROMPT,
  writes,
} from "../../support/decision-http";
import { ORCHARD, visit } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-5-04 K-03, gate-2 amendment (C-17), QA: nothing is sent until the owner confirms. The
// developer's dialog tests answer the cancel decision at once, so a decision sent on opening the
// dialog closes the dialog before their `writes` assertion is reached; here the cancel decision's
// answer is held, so the dialog stays open and the assertion that guards the claim is the one that
// fails. Contrast (one element: the confirm click): the same held route receives exactly one
// cancel decision once the owner confirms. The device is in New York.
inDeviceZone();

const V = visit("2026-12-02T09:00:00Z", "2026-12-02T10:00:00Z", "awaiting_decision", ORCHARD);
const CANCELLED: Visit = { ...V, state: "cancelled" };
const CONFIRM_TITLE = "Odwołać wizytę na dobre?";
const CONFIRM = "Odwołaj wizytę";

let close: (() => void) | undefined;
let release: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  release?.();
  release = undefined;
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function openHeld() {
  const held = deferredReply();
  release = () => {
    held.resolve({ status: 200, body: CANCELLED });
  };
  const app = openPrompted("/", () => Promise.resolve(awaiting(V)), {
    routes: { [`POST ${decisionUrl(V.id, "cancel")}`]: () => held.promise },
  });
  close = app.unmount;
  return { ...app, user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) }) };
}

async function openConfirmation(user: ReturnType<typeof userEvent.setup>): Promise<HTMLElement> {
  const prompt = await screen.findByRole("region", { name: PROMPT });
  await user.click(within(prompt).getByRole("button", { name: CANCEL_FOR_GOOD }));
  return screen.findByRole("dialog", { name: CONFIRM_TITLE });
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 30));
  });
}

describe("K-03 (QA): cancel for good sends nothing until the owner confirms", () => {
  it("with the dialog open and the server not yet answering, no write has left", async () => {
    const { calls, user } = openHeld();

    const dialog = await openConfirmation(user);
    await settle();

    expect(writes(calls)).toEqual([]);
    expect(within(dialog).getByRole("button", { name: CONFIRM })).toBeEnabled();
  });

  it("contrast: the confirm click sends exactly one cancel decision on the same held route", async () => {
    const { calls, user } = openHeld();

    const dialog = await openConfirmation(user);
    await settle();
    await user.click(within(dialog).getByRole("button", { name: CONFIRM }));

    await waitFor(() => {
      expect(writes(calls)).toEqual([
        expect.objectContaining({ method: "POST", url: decisionUrl(V.id, "cancel") }),
      ]);
    });
  });
});
