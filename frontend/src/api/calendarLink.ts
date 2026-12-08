import { apiRequest } from "./client";

// Shapes of backend/app/api/calendar_link.py (LinkCompleteIn, LinkStartOut, LinkStatusOut,
// UnlinkOut), written by hand and checked against the OpenAPI document by the backend's contract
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

export interface Unlinked {
  status: "not_linked";
  access: "withdrawn" | "pending" | "remove_by_hand";
}

export const LINK_PATH = "/api/calendar-link";
const START_PATH = "/api/calendar-link/start";
const COMPLETE_PATH = "/api/calendar-link/complete";
// The two 409 details of backend/app/main.py; any other 409 reads as a refused link.
const TRY_LATER = "try again later";

// Not exported, as the result unions in notes.ts: the contract check compares every exported type.
type StatusResult = { kind: "read"; status: LinkState["status"] } | { kind: "failed" };
type Refusal = { kind: "refused" } | { kind: "tryLater" } | { kind: "unavailable" };
type StartResult = { kind: "started"; url: string } | Refusal;
type CompleteResult = { kind: "linked" } | Refusal;
type UnlinkResult = { kind: "unlinked"; access: Unlinked["access"] } | { kind: "failed" };

const STATUSES: readonly LinkState["status"][] = ["not_linked", "linked", "held", "access_lost"];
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
  return status === null ? { kind: "failed" } : { kind: "read", status };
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
