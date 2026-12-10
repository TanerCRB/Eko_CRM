import { act, render, screen, within } from "@testing-library/react";
import { vi } from "vitest";
import { App } from "../../src/App";
import type { ActionList, ActionReminders } from "../../src/api/actions";
import type { Problem, SessionInfo } from "../../src/api/auth";
import type { LinkState } from "../../src/api/calendarLink";
import type {
  CustomerList,
  CustomerRecord,
  CustomerSaved,
  CustomerSummary,
  ValidationProblem,
} from "../../src/api/customers";
import type { NoteList } from "../../src/api/notes";
import type { VoivodeshipList } from "../../src/api/reference";
import type { RepList } from "../../src/api/reps";
import { RemindersProvider } from "../../src/features/actions/RemindersProvider";
import { LinkStatusProvider } from "../../src/features/calendar/LinkStatusProvider";
import { SessionContext } from "../../src/features/session/sessionContext";

// EKO-3-14: the customers screen with its list, the side sheet over it and the record's own
// requests, all answered at the HTTP boundary. Every request is recorded as "METHOD path?query",
// so a test can state its whole request log literally. The providers stand as in mount.tsx but
// outside StrictMode, so every read counts once. Names and values are invented (ADR-0005).

export const REMINDERS_URL = "/api/reminders";
export const LINK_URL = "/api/calendar-link";
export const REPS_URL = "/api/reps";
export const CUSTOMERS_URL = "/api/customers";
export const VOIVODESHIPS_URL = "/api/reference/voivodeships";
export const OWNER = { subject: "synthetic-rep-0314", name: "Anna Arkuszowa" };

// Bodies are typed by the contracts layer, so a contract change breaks these stubs at compile time.
export type SheetReply =
  | { status: 200 | 201; body: CustomerRecord | CustomerSaved }
  | { status: 200; body: CustomerList | NoteList | ActionList | VoivodeshipList }
  | { status: 422; body: ValidationProblem }
  | { status: 403 | 404 | 409 | 500; body: Problem };
export type SheetSource = SheetReply | (() => Promise<SheetReply>);

export interface SheetCall {
  method: string;
  // The path with its query exactly as sent, e.g. "/api/customers?q=Rzepak".
  url: string;
  body: unknown;
}

// A list answer is picked by the decoded `q`, `owner` and `state` it carries ("" for one not
// carried), written "q|owner|state", so a test does not depend on how the SPA encodes them.
export type ListRoutes = Record<string, SheetSource>;

export function listOf(...items: CustomerSummary[]): SheetReply {
  return { status: 200, body: { items } };
}

export function summary(id: string, name: string, archived = false, country = "PL"): CustomerSummary {
  return { id, name, country, archived };
}

export function recordOf(id: string, name: string, overrides: Partial<CustomerRecord> = {}): CustomerRecord {
  return {
    id,
    name,
    country: "PL",
    contacts: [],
    street: null,
    postal_code: null,
    town: null,
    voivodeship: null,
    county: null,
    tax_id: null,
    archived: false,
    ...overrides,
  };
}

export const NOT_FOUND: SheetReply = { status: 404, body: { detail: "not found" } };
export const FAILED: SheetReply = { status: 500, body: { detail: "internal error" } };
export const NO_NOTES: SheetReply = { status: 200, body: { items: [] } };
export const REGISTER: VoivodeshipList = {
  as_of: "2026-01-01",
  voivodeships: [{ name: "mazowieckie", counties: ["warszawski zachodni"] }],
};

export function idOf(position: number): string {
  return `3e140000-0000-4000-8000-${String(position).padStart(12, "0")}`;
}

let session: SessionInfo | null = null;

export function stubSheetApp(
  roles: SessionInfo["roles"],
  lists: ListRoutes,
  routes: Record<string, SheetSource> = {},
) {
  session = { subject: "synthetic-staff-0314", name: "Ewa Arkusz", roles };
  const calls: SheetCall[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(href, "http://spa.test");
      const method = init?.method ?? "GET";
      const body = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
      const json = (value: unknown, status = 200) =>
        new Response(JSON.stringify(value), {
          status,
          headers: { "content-type": "application/json" },
        });
      calls.push({ method, url: url.pathname + url.search, body });
      if (method === "GET" && url.pathname === REMINDERS_URL) {
        const reminders: ActionReminders = { count: 0, items: [] };
        return json(reminders);
      }
      if (method === "GET" && url.pathname === LINK_URL) {
        const link: LinkState = { status: "linked" };
        return json(link);
      }
      if (method === "GET" && url.pathname === REPS_URL) {
        const reps: RepList = { items: [OWNER] };
        return json(reps);
      }
      let source: SheetSource | undefined;
      if (method === "GET" && url.pathname === CUSTOMERS_URL) {
        const key = ["q", "owner", "state"].map((name) => url.searchParams.get(name) ?? "").join("|");
        source = lists[key];
      } else {
        source = routes[`${method} ${url.pathname}`];
      }
      if (source === undefined) {
        throw new Error(`Unexpected request ${method} ${href}`);
      }
      const reply = typeof source === "function" ? await source() : source;
      return json(reply.body, reply.status);
    }),
  );
  return { calls };
}

// Every request, as "METHOD path?query".
export function fullLog(calls: readonly SheetCall[]): string[] {
  return calls.map((call) => `${call.method} ${call.url}`);
}

// The customer screens' requests in the form the tests state literally; the shell's own reads
// (reminders, calendar link) are left out, as they are unchanged by this task.
export function log(calls: readonly SheetCall[]): string[] {
  return fullLog(calls).filter((entry) => !entry.includes(REMINDERS_URL) && !entry.includes(LINK_URL));
}

export function listReads(calls: readonly SheetCall[]): string[] {
  return log(calls).filter((entry) => /^GET \/api\/customers(\?|$)/.test(entry));
}

let unmount: (() => void) | undefined;

export function mountAt(path: string) {
  window.history.replaceState(null, "", path);
  const signedIn = session;
  act(() => {
    unmount = render(
      <SessionContext value={signedIn}>
        <RemindersProvider>
          <LinkStatusProvider>
            <App />
          </LinkStatusProvider>
        </RemindersProvider>
      </SessionContext>,
    ).unmount;
  });
}

export function unmountApp() {
  act(() => unmount?.());
  unmount = undefined;
  session = null;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
}

// Lets answers already released travel through the client and into the screen.
export async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 50));
  });
}

export async function historyStep(step: "back" | "forward") {
  const moved = new Promise<void>((done) => {
    window.addEventListener(
      "popstate",
      () => {
        done();
      },
      { once: true },
    );
  });
  if (step === "back") {
    window.history.back();
  } else {
    window.history.forward();
  }
  await act(async () => {
    await moved;
  });
}

export function table(): HTMLElement {
  return screen.getByRole("table", { name: "Lista klientów" });
}

export function region(): HTMLElement {
  return screen.getByRole("region", { name: "Lista klientów" });
}

// The table's body rows, without the header row.
export function bodyRows(): HTMLElement[] {
  const groups = within(table()).getAllByRole("rowgroup");
  const body = groups.at(-1);
  if (body === undefined) {
    throw new Error("the table has no row group");
  }
  return within(body).queryAllByRole("row");
}

export function rowLink(name: string, position = 0): HTMLElement {
  const link = within(table()).getAllByRole("link", { name }).at(position);
  if (link === undefined) {
    throw new Error(`no table link ${name} at ${String(position)}`);
  }
  return link;
}

export function sheet(name: string): HTMLElement {
  return screen.getByRole("dialog", { name });
}

export function stateButton(name: "Aktywni" | "Archiwum" | "Wszyscy"): HTMLElement {
  return within(screen.getByRole("group", { name: "Status klienta" })).getByRole("button", { name });
}

export function searchBox(): HTMLElement {
  return screen.getByRole("searchbox", { name: "Szukaj klientów" });
}

export function ownerSelect(): HTMLSelectElement {
  const select = screen.getByRole("combobox", { name: "Opiekun klienta" });
  if (!(select instanceof HTMLSelectElement)) {
    throw new Error("the owner selector is not a select");
  }
  return select;
}
