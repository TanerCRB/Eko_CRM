import { completeLink } from "../../api/calendarLink";
import { LINK_CALLBACK_PATH } from "./paths";

type Completion = ReturnType<typeof completeLink>;

// What the provider handed the callback address. `complete` sends the completion the first time
// it is called and hands every later caller the same answer, so a page mounted twice (StrictMode,
// a remount) sends one request.
export type LinkCallback =
  | { kind: "returned"; complete: () => Completion }
  | { kind: "notReturned"; consentRefused: boolean };

// Run once at page start, before anything is rendered or sent: the address bar is replaced by
// the bare callback path, so `code` and `state` stay in this closure only. They reach no history
// entry, no login `return_to` and no storage (K-06; ADR-0006 *Binding*, step 3). With `error`, or
// without both values, nothing is ever sent (A-02 of the backend: the transaction is purged).
// Only the `error` code is read: `error_description` is free text anyone can put into a link
// sent to a rep, so it is never kept or shown (B-01).
export function takeLinkCallback(location: Location, history: History): LinkCallback | null {
  if (location.pathname !== LINK_CALLBACK_PATH) {
    return null;
  }
  const query = new URLSearchParams(location.search);
  history.replaceState(null, "", LINK_CALLBACK_PATH);
  const code = query.get("code");
  const state = query.get("state");
  if (query.has("error") || code === null || code === "" || state === null || state === "") {
    return { kind: "notReturned", consentRefused: query.get("error") === "access_denied" };
  }
  let sent: Completion | undefined;
  return {
    kind: "returned",
    complete: () => (sent ??= completeLink({ code, state })),
  };
}
