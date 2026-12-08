import type { SessionInfo } from "../../api/auth";
import { messages } from "../../i18n/pl";

// The profile's one role line, by precedence manager, rep, administrator (EKO-1-42 G-3 A); `null`
// when no known role is held. Display only: the server decides every request from the token.
export function roleLabel(roles: readonly SessionInfo["roles"][number][]): string | null {
  if (roles.includes("manager")) {
    return messages.account.roles.manager;
  }
  if (roles.includes("rep")) {
    return messages.account.roles.rep;
  }
  if (roles.includes("administrator")) {
    return messages.account.roles.administrator;
  }
  return null;
}

// The first letters of the name's first and last words (G-7 A), whole code points, upper-cased
// without a locale argument (ADR-0001-C14), which is the same for every Polish letter. `null` for
// no name, so the avatar never shows letters of a fallback label or of the subject.
export function initials(name: string | null): string | null {
  const words = (name ?? "").trim().split(/\s+/).filter((word) => word !== "");
  const first = words[0];
  if (first === undefined) {
    return null;
  }
  const last = words.length > 1 ? words[words.length - 1] : undefined;
  return [first, last]
    .map((word) => (word === undefined ? "" : (Array.from(word)[0] ?? "")))
    .join("")
    .toUpperCase();
}
