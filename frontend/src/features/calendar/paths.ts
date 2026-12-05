// Fixed SPA locations of the calendar link (EKO-5-01). The callback is the redirect address
// registered with the provider (ADR-0006 *OAuth flow and scope*); it keeps no query once read.
export const CALENDAR_PATH = "/kalendarz-google";
export const LINK_CALLBACK_PATH = "/google-link/callback";

export function isCalendarPath(path: string): boolean {
  return path === CALENDAR_PATH || path === LINK_CALLBACK_PATH;
}
