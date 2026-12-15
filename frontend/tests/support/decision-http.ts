import { act, waitFor } from "@testing-library/react";
import type { SessionInfo } from "../../src/api/auth";
import type { Visit } from "../../src/api/visits";
import {
  type CalendarReply,
  type CalendarSource,
  linkState,
  openApp,
  type SentRequest,
  VISITS_URL,
} from "./calendar-link-http";

// EKO-5-04: the signed-in app (mount, session gate and every provider) with the prompt read
// stubbed. No link, so no page-open read runs beside it. Synthetic values only (ADR-0005).

export const AWAITING_URL = "/api/visits/awaiting-decision";
export const PROMPT = "Wizyta usunięta w Kalendarzu Google";
export const RESCHEDULE = "Przełóż na inny termin";
export const CANCEL_FOR_GOOD = "Odwołaj na dobre";
export const POSTPONE = "Zdecyduję później";
export const DECISION_BADGE = "Oczekuje na decyzję";

export function decisionUrl(id: string, choice: "reschedule" | "cancel"): string {
  return `${VISITS_URL}/${id}/decision/${choice}`;
}

export function awaiting(...items: Visit[]): CalendarReply {
  return { status: 200, body: { items } };
}

// The routes the visit's own view reads, with no notes.
export function visitView(visit: Visit): Record<string, CalendarSource> {
  return {
    [`GET ${VISITS_URL}/${visit.id}`]: { status: 200, body: visit },
    [`GET ${VISITS_URL}/${visit.id}/notes`]: { status: 200, raw: JSON.stringify({ items: [] }) },
  };
}

export function openPrompted(
  href: string,
  prompt: CalendarSource,
  {
    roles = ["rep"],
    routes = {},
  }: { roles?: SessionInfo["roles"]; routes?: Record<string, CalendarSource> } = {},
) {
  return openApp(href, linkState("not_linked"), {
    roles,
    routes: { [`GET ${AWAITING_URL}`]: prompt, ...routes },
  });
}

export function promptReads(calls: readonly SentRequest[]): number {
  return calls.filter((call) => call.method === "GET" && call.url === AWAITING_URL).length;
}

export function writes(calls: readonly SentRequest[]): SentRequest[] {
  return calls.filter((call) => call.method !== "GET");
}

// Waits until `count` prompt reads have left and their answers had time to render, so a test can
// assert that something is absent after the read, not before it.
export async function promptReadSettled(calls: readonly SentRequest[], count = 1): Promise<void> {
  await waitFor(() => {
    if (promptReads(calls) < count) {
      throw new Error(`waiting for prompt read ${String(count)}`);
    }
  });
  await act(async () => {
    await new Promise((done) => setTimeout(done, 30));
  });
}
