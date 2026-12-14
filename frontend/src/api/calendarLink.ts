import { isInstant } from "../time/warsaw";
import { apiRequest } from "./client";

// Shapes of backend/app/api/calendar_link.py (LinkCompleteIn, LinkStartOut, LinkStatusOut,
// LinkStatusReadOut, CalendarReadOut, UnlinkOut), written by hand and checked against the OpenAPI document by the backend's contract
// check (EKO-1-35). The start body is the empty object, sent as a literal: a link names no
// provider and no subject (C-1 A). No answer carries a token or a code; the code and `state` go
// out only in the completion body, never in a URL, a log line or browser storage (K-06).

// What the provider handed the callback page, sent as the body of the completion.
export interface LinkCompletionInput {
  code: string;
  state: string;
}

// The provider's consent page address: the one answer that carries `state` and the PKCE challenge.
export interface LinkStart {
  consent_url: string;
}

// The caller's own link only; `access_lost` is the one status the reconnect notice is shown for.
// `held` (EKO-5-02, Q-A5 A): the link is stored but not used, so nothing reaches that calendar.
export interface LinkState {
  status: "not_linked" | "linked" | "held" | "access_lost";
}

// The status read's answer (EKO-5-03): `last_read_at` is the instant of the last completed read of
// the caller's own calendar, left out (or null) until the first one since linking.
export interface LinkStatusRead {
  status: "not_linked" | "linked" | "held" | "access_lost";
  last_read_at?: string | null;
}

// The page-open read's answer: `started` is false inside the owner's 30 s limit or without a
// working link. `requested_at` is the instant of the read to wait for, this one or the owner's
// standing one; only a completed read with `last_read_at` at or after it is that read (R-02).
// Left out (or null) when there is none to wait for.
export interface CalendarRead {
  started: boolean;
  requested_at?: string | null;
}

export interface Unlinked {
  status: "not_linked";
  access: "withdrawn" | "pending" | "remove_by_hand";
}

export const LINK_PATH = "/api/calendar-link";
const START_PATH = "/api/calendar-link/start";
const COMPLETE_PATH = "/api/calendar-link/complete";
const READ_PATH = "/api/calendar-link/read";
// The two 409 details of backend/app/main.py; any other 409 reads as a refused link.
const TRY_LATER = "try again later";

// Not exported, as the result unions in notes.ts: the contract check compares every exported type.
type StatusResult =
  | { kind: "read"; status: LinkStatusRead["status"]; lastReadAt: string | null }
  | { kind: "failed" };
type ReadRequestResult =
  | { kind: "answered"; started: CalendarRead["started"]; requestedAt: string | null }
  | { kind: "failed" };
type Refusal = { kind: "refused" } | { kind: "tryLater" } | { kind: "unavailable" };
type StartResult = { kind: "started"; url: string } | Refusal;
type CompleteResult = { kind: "linked" } | Refusal;
type UnlinkResult = { kind: "unlinked"; access: Unlinked["access"] } | { kind: "failed" };

const STATUSES: readonly LinkStatusRead["status"][] = ["not_linked", "linked", "held", "access_lost"];
const ACCESS: readonly Unlinked["access"][] = ["withdrawn", "pending", "remove_by_hand"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function oneOf<T extends string>(values: readonly T[], value: unknown): T | null {
  return values.find((entry) => entry === value) ?? null;
}

function refusal(response: Awaited<ReturnType<typeof apiRequest>>): Refusal {
  if (response.kind === "unavailable") {
    return { kind: "unavailable" };
  }
  if (response.kind === "failed" && response.status === 409) {
    const detail = isRecord(response.body) ? response.body["detail"] : undefined;
    return detail === TRY_LATER ? { kind: "tryLater" } : { kind: "refused" };
  }
  return { kind: "refused" };
}

// Only an absolute https address is opened: anything else (a `javascript:` URL included) is an
// answer outside the contract.
function consentAddress(body: unknown): string | null {
  const url = isRecord(body) ? body["consent_url"] : undefined;
  if (typeof url !== "string") {
    return null;
  }
  try {
    return new URL(url).protocol === "https:" ? url : null;
  } catch {
    return null;
  }
}

// Any refusal, a 403 for a session without `rep` included, and any answer outside the contract
// is a failure; the shell shows nothing for one (K-04, Q-G3 A).
export async function readLinkStatus(): Promise<StatusResult> {
  const response = await apiRequest(LINK_PATH);
  if (response.kind !== "ok" || !isRecord(response.body)) {
    return { kind: "failed" };
  }
  const status = oneOf(STATUSES, response.body["status"]);
  const lastReadAt = response.body["last_read_at"];
  if (status === null) {
    return { kind: "failed" };
  }
  if (lastReadAt === undefined || lastReadAt === null) {
    return { kind: "read", status, lastReadAt: null };
  }
  return typeof lastReadAt === "string" && isInstant(lastReadAt)
    ? { kind: "read", status, lastReadAt }
    : { kind: "failed" };
}

// The page-open read (EKO-5-03 K-06): asks the worker for an immediate read of the caller's own
// calendar. The body is the empty object: the owner is the session's subject. `started` is false
// inside the owner's 30 s limit or without a working link; neither fails the page. A started read
// without its instant is outside the contract (A-07): there would be nothing to wait for.
export async function requestCalendarRead(): Promise<ReadRequestResult> {
  const response = await apiRequest(READ_PATH, { method: "POST", body: {} });
  if (response.kind !== "ok" || !isRecord(response.body)) {
    return { kind: "failed" };
  }
  const started = response.body["started"];
  const requestedAt = response.body["requested_at"];
  if (typeof started !== "boolean") {
    return { kind: "failed" };
  }
  if (requestedAt === undefined || requestedAt === null) {
    return started ? { kind: "failed" } : { kind: "answered", started, requestedAt: null };
  }
  return typeof requestedAt === "string" && isInstant(requestedAt)
    ? { kind: "answered", started, requestedAt }
    : { kind: "failed" };
}

export async function startLink(): Promise<StartResult> {
  const response = await apiRequest(START_PATH, { method: "POST", body: {} });
  if (response.kind !== "ok") {
    return refusal(response);
  }
  const url = consentAddress(response.body);
  return url === null ? { kind: "refused" } : { kind: "started", url };
}

export async function completeLink(completion: LinkCompletionInput): Promise<CompleteResult> {
  const response = await apiRequest(COMPLETE_PATH, { method: "POST", body: completion });
  if (response.kind !== "ok") {
    return refusal(response);
  }
  // A held link is stored too; the shell's status read says that nothing is written to it yet.
  const status = isRecord(response.body) ? response.body["status"] : undefined;
  return status === "linked" || status === "held" ? { kind: "linked" } : { kind: "refused" };
}

export async function unlink(): Promise<UnlinkResult> {
  const response = await apiRequest(LINK_PATH, { method: "DELETE" });
  if (response.kind !== "ok" || !isRecord(response.body) || response.body["status"] !== "not_linked") {
    return { kind: "failed" };
  }
  const access = oneOf(ACCESS, response.body["access"]);
  return access === null ? { kind: "failed" } : { kind: "unlinked", access };
}
