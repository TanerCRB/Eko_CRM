import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { Problem, SessionInfo } from "../../../src/api/auth";
import type { CustomerList, CustomerSummary } from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import type { RepList } from "../../../src/api/reps";
import { mount } from "../../../src/mount";
import { CUSTOMERS_URL } from "../../support/customers-http";
import { SESSION_URL } from "../../support/http";
import { warmCustomerScreens } from "../../support/customers-warm";

// EKO-3-07 K-07, QA contrasts (A-07 of the developer report): the 403, 404, 5xx and a 409 with
// another detail each show their own text. Every case is the same screen, the same selection and
// the same target; the only element that differs is the answer to the one POST. A refusal the
// server states (403, 404, the 409 `target not accepted`) says nothing changed; an answer that may
// hide an applied change (5xx, a 409 with any other detail) never claims that. Staff and customer
// names are invented (ADR-0005).

const REPS_URL = "/api/reps";
const REASSIGN_URL = "/api/customers/reassign";
const TITLE = "Przekazać klientów innemu handlowcowi?";
const OPEN_DIALOG = "Przekaż zaznaczonych klientów";
const CONFIRM = "Przekaż klientów";
const NOTHING_CHANGED = "Nic nie zostało zmienione.";
const REFUSED = "Twoje konto nie może przekazywać klientów. Nic nie zostało zmienione.";
const NOT_FOUND =
  "Nie przekazano klientów: części z nich nie ma już na Twojej liście. Nic nie zostało zmienione.";
const TARGET_REFUSED =
  "Nie przekazano klientów: wybrany handlowiec nie może ich przejąć. Nic nie zostało zmienione.";
const FAILED = "Nie udało się przekazać klientów. Odśwież listę i sprawdź, czy zmiana nastąpiła.";

type Reply = { status: 403 | 404 | 409 | 500 | 502; body: Problem };

const KOWAL: CustomerSummary = {
  id: "7a8b9c0d-0000-4000-8000-0000000a0701",
  name: "Kowal Agro QA",
  country: "PL",
  archived: false,
};
const NOWAK: CustomerSummary = {
  id: "7a8b9c0d-0000-4000-8000-0000000a0702",
  name: "Nowak Farma QA",
  country: "PL",
  archived: false,
};

interface Sent {
  method: string;
  url: string;
}

function stubScreen(reply: Reply) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(href, "http://spa.test");
      const method = init?.method ?? "GET";
      sent.push({ method, url: href });
      await Promise.resolve();
      const json = (payload: unknown, status = 200) =>
        new Response(JSON.stringify(payload), {
          status,
          headers: { "content-type": "application/json" },
        });
      if (method === "GET" && url.pathname === SESSION_URL) {
        const session: SessionInfo = {
          subject: "synthetic-staff-0307q",
          name: "Maria Kierownik",
          roles: ["manager"],
        };
        return json(session);
      }
      if (method === "GET" && url.pathname === REPS_URL) {
        const reps: RepList = { items: [{ subject: "synthetic-rep-0711", name: "Anna Testowa" }] };
        return json(reps);
      }
      if (method === "GET" && url.pathname === CUSTOMERS_URL) {
        const list: CustomerList = { items: [KOWAL, NOWAK] };
        return json(list);
      }
      if (method === "POST" && url.pathname === REASSIGN_URL) {
        return json(reply.body, reply.status);
      }
      throw new Error(`Unexpected request ${method} ${href}`);
    }),
  );
  return { sent };
}

let unmount: (() => void) | undefined;

beforeAll(warmCustomerScreens);

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  act(() => unmount?.());
  unmount = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 50));
  });
}

function listReads(sent: readonly Sent[]) {
  return sent.filter((request) => request.method === "GET" && request.url.startsWith(CUSTOMERS_URL))
    .length;
}

// Mounts the screen, selects Kowal, picks the target, confirms once; returns what was sent.
async function confirmWith(reply: Reply) {
  const { sent } = stubScreen(reply);
  const user = userEvent.setup({ delay: null });
  window.history.replaceState(null, "", "/klienci");
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
  await user.click(await screen.findByRole("checkbox", { name: `Zaznacz: ${KOWAL.name}` }));
  const select = await screen.findByRole("combobox", { name: "Nowy opiekun" });
  await waitFor(() => {
    expect(within(select).getByRole("option", { name: "Anna Testowa" })).toBeInTheDocument();
  });
  await user.selectOptions(select, "Anna Testowa");
  await settle();
  const readsBefore = listReads(sent);
  await user.click(screen.getByRole("button", { name: OPEN_DIALOG }));
  const dialog = await screen.findByRole("dialog", { name: TITLE });
  await user.click(within(dialog).getByRole("button", { name: CONFIRM }));
  const alert = await screen.findByRole("alert");
  await settle();
  return { sent, alert, readsBefore };
}

const cases: [string, Reply, string][] = [
  ["403", { status: 403, body: { detail: "not permitted" } }, REFUSED],
  ["404", { status: 404, body: { detail: "not found" } }, NOT_FOUND],
  ["409 target not accepted", { status: 409, body: { detail: "target not accepted" } }, TARGET_REFUSED],
  ["409 with another detail", { status: 409, body: { detail: "conflict" } }, FAILED],
  ["500", { status: 500, body: { detail: "internal error" } }, FAILED],
  ["502", { status: 502, body: { detail: "bad gateway" } }, FAILED],
];

describe("K-07 QA: each refusal answer shows its own text and nothing as moved", () => {
  it.each(cases)("a %s shows its text", async (_name, reply, text) => {
    const { sent, alert, readsBefore } = await confirmWith(reply);

    expect(alert).toHaveTextContent(text);
    expect(screen.queryByText(/Przekazano klientów/)).not.toBeInTheDocument();
    expect(sent.filter((request) => request.method === "POST")).toHaveLength(1);
    expect(listReads(sent)).toBe(readsBefore);
    expect(screen.getByRole("checkbox", { name: `Zaznacz: ${KOWAL.name}` })).toBeChecked();
  });

  it.each(cases.filter(([, reply]) => reply.status >= 500 || reply.body.detail === "conflict"))(
    "a %s never claims that nothing changed",
    async (_name, reply) => {
      const { alert } = await confirmWith(reply);

      expect(alert.textContent).not.toContain(NOTHING_CHANGED);
    },
  );
});
