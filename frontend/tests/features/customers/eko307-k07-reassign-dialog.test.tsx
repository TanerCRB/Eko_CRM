import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import type { Problem, SessionInfo } from "../../../src/api/auth";
import type {
  CustomerList,
  CustomerSummary,
  ReassignmentInput,
  ValidationProblem,
} from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import type { RepEntry, RepList } from "../../../src/api/reps";
import { mount } from "../../../src/mount";
import { CUSTOMERS_URL, deferred } from "../../support/customers-http";
import { SESSION_URL } from "../../support/http";
import { warmCustomerScreens } from "../../support/customers-warm";

// EKO-3-07 K-07: the manager's reassignment on the Customers screen. Presentation only: who may
// reassign is K-01 (the server refuses every non-manager), and what moves is K-02..K-05. Staff
// and customer names are invented (ADR-0005).

const REPS_URL = "/api/reps";
const REASSIGN_URL = "/api/customers/reassign";

const ANNA: RepEntry = { subject: "synthetic-rep-0701", name: "Anna Testowa" };
const BOGDAN: RepEntry = { subject: "synthetic-rep-0702", name: "Bogdan Przykładowy" };

const SELECT_TARGET = "Nowy opiekun";
const OPEN_DIALOG = "Przekaż zaznaczonych klientów";
const CONFIRM = "Przekaż klientów";
const TITLE = "Przekazać klientów innemu handlowcowi?";
const CONSEQUENCE = (names: string, target: string) =>
  `Klienci: ${names}. Nowy opiekun: ${target}. ` +
  "Przejdą do niego ci klienci, ich przyszłe wizyty i otwarte zadania. " +
  "Wizyty, które już minęły, i notatki zostają przy dotychczasowym opiekunie i ich autorach. " +
  "Przyszłe wizyty zostaną oznaczone do przeniesienia do kalendarza nowego opiekuna; " +
  "żaden kalendarz nie został jeszcze zmieniony.";
const REASSIGNED = (count: number) => `Przekazano klientów: ${String(count)}.`;
const TARGET_REFUSED =
  "Nie przekazano klientów: wybrany handlowiec nie może ich przejąć. Nic nie zostało zmienione.";
const REJECTED = "Nie przekazano klientów: serwer odrzucił ten wybór. Nic nie zostało zmienione.";

type ReassignReply =
  | { status: 204 }
  | { status: 409; body: Problem }
  | { status: 422; body: ValidationProblem }
  | { status: 403 | 404 | 500; body: Problem };
type ReassignSource = ReassignReply | (() => Promise<ReassignReply>);

interface Sent {
  method: string;
  url: string;
  body: unknown;
}

let lastId = 0;

function customer(name: string, archived = false): CustomerSummary {
  lastId += 1;
  return {
    id: `7a8b9c0d-0000-4000-8000-${String(lastId).padStart(12, "0")}`,
    name,
    country: "PL",
    archived,
  };
}

// Lists are routed by their `state` ("" when not carried); every request is recorded.
function stubScreen(
  roles: SessionInfo["roles"],
  options: {
    reps?: RepEntry[];
    lists: Record<string, CustomerList>;
    reassign?: ReassignSource;
  },
) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(href, "http://spa.test");
      const method = init?.method ?? "GET";
      const body = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
      sent.push({ method, url: href, body });
      const json = (payload: unknown, status = 200) =>
        new Response(JSON.stringify(payload), {
          status,
          headers: { "content-type": "application/json" },
        });
      if (method === "GET" && url.pathname === SESSION_URL) {
        const session: SessionInfo = { subject: "synthetic-staff-0307", name: "Maria Kierownik", roles };
        return json(session);
      }
      if (method === "GET" && url.pathname === REPS_URL) {
        const reps: RepList = { items: options.reps ?? [ANNA, BOGDAN] };
        return json(reps);
      }
      if (method === "GET" && url.pathname === CUSTOMERS_URL) {
        const list = options.lists[url.searchParams.get("state") ?? ""];
        if (list === undefined) {
          throw new Error(`Unexpected list request ${href}`);
        }
        return json(list);
      }
      if (method === "POST" && url.pathname === REASSIGN_URL && options.reassign !== undefined) {
        const source = options.reassign;
        const reply = typeof source === "function" ? await source() : source;
        return reply.status === 204
          ? new Response(null, { status: 204 })
          : json(reply.body, reply.status);
      }
      throw new Error(`Unexpected request ${method} ${href}`);
    }),
  );
  return { sent };
}

function posts(sent: readonly Sent[]) {
  return sent.filter((request) => request.method !== "GET");
}

function listReads(sent: readonly Sent[]) {
  return sent.filter(
    (request) => request.method === "GET" && request.url.startsWith(CUSTOMERS_URL),
  ).length;
}

let unmount: (() => void) | undefined;

function mountScreen() {
  window.history.replaceState(null, "", "/klienci");
  document.body.innerHTML = '<div id="root"></div>';
  act(() => {
    unmount = mount(document);
  });
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 50));
  });
}

function checkbox(name: string) {
  return screen.getByRole("checkbox", { name: `Zaznacz: ${name}` });
}

function targetSelect() {
  return screen.findByRole("combobox", { name: SELECT_TARGET });
}

function openButton() {
  return screen.getByRole("button", { name: OPEN_DIALOG });
}

// Selects the named customers and the target, waiting until the reps are offered.
async function choose(user: ReturnType<typeof userEvent.setup>, names: string[], target: string) {
  for (const name of names) {
    await user.click(await screen.findByRole("checkbox", { name: `Zaznacz: ${name}` }));
  }
  const select = await targetSelect();
  await waitFor(() => {
    expect(within(select).getByRole("option", { name: target })).toBeInTheDocument();
  });
  await user.selectOptions(select, target);
}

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

describe("K-07: a manager selects customers and a target and confirms one reassignment", () => {
  it("the Customers screen offers each customer for selection and every rep of GET /api/reps as target", async () => {
    const kowal = customer("Kowal Agro");
    const nowak = customer("Nowak Farma");
    const { sent } = stubScreen(["manager"], { lists: { "": { items: [kowal, nowak] } } });
    mountScreen();

    await screen.findByRole("link", { name: "Kowal Agro" });
    expect(checkbox("Kowal Agro")).not.toBeChecked();
    expect(checkbox("Nowak Farma")).not.toBeChecked();
    const select = await targetSelect();
    // G-3 A edge: nothing is filtered out, so a customer's current owner is offered too.
    await waitFor(() => {
      expect(within(select).getAllByRole("option").map((option) => option.textContent)).toEqual([
        "Wybierz handlowca",
        "Anna Testowa",
        "Bogdan Przykładowy",
      ]);
    });
    expect(sent.some((request) => request.url === REPS_URL)).toBe(true);
    expect(openButton()).toBeDisabled();
  });

  it("the confirmation names the customers and target and states what moves, what stays and that no calendar changed", async () => {
    const { sent } = stubScreen(["manager"], {
      lists: { "": { items: [customer("Kowal Agro"), customer("Nowak Farma")] } },
      reassign: { status: 204 },
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await choose(user, ["Kowal Agro", "Nowak Farma"], "Bogdan Przykładowy");

    await user.click(openButton());

    const dialog = await screen.findByRole("dialog", { name: TITLE });
    expect(dialog).toHaveAccessibleDescription(
      CONSEQUENCE("Kowal Agro, Nowak Farma", "Bogdan Przykładowy"),
    );
    expect(dialog.textContent).not.toMatch(/kalendarz\w* (został|zostały|jest) (już )?(zmienion|przeniesion)/);
    expect(posts(sent)).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: "Wróć" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(posts(sent)).toEqual([]);
  });

  it("confirming sends one POST naming the selected identifiers and the target, and after 204 the list is read again", async () => {
    const kowal = customer("Kowal Agro");
    const nowak = customer("Nowak Farma");
    const mazur = customer("Mazur Sad");
    const { sent } = stubScreen(["manager"], {
      lists: { "": { items: [kowal, nowak, mazur] } },
      reassign: { status: 204 },
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await choose(user, ["Kowal Agro", "Mazur Sad"], "Anna Testowa");
    await settle();
    const readsBefore = listReads(sent);

    await user.click(openButton());
    const dialog = await screen.findByRole("dialog", { name: TITLE });
    await user.click(within(dialog).getByRole("button", { name: CONFIRM }));

    expect(await screen.findByText(REASSIGNED(2))).toBeVisible();
    const expected: ReassignmentInput = { customer_ids: [kowal.id, mazur.id], target: ANNA.subject };
    expect(posts(sent)).toEqual([{ method: "POST", url: REASSIGN_URL, body: expected }]);
    await waitFor(() => {
      expect(listReads(sent)).toBe(readsBefore + 1);
    });
    await screen.findByRole("link", { name: "Kowal Agro" });
    expect(checkbox("Kowal Agro")).not.toBeChecked();
    expect(checkbox("Mazur Sad")).not.toBeChecked();
  });

  const refusals: [string, ReassignReply, string][] = [
    ["409", { status: 409, body: { detail: "target not accepted" } }, TARGET_REFUSED],
    [
      "422",
      {
        status: 422,
        body: { detail: [{ type: "too_long", loc: ["body", "customer_ids"], msg: "List too long" }] },
      },
      REJECTED,
    ],
  ];

  it.each(refusals)("a %s is shown as a refusal and nothing is shown as moved", async (_status, reply, text) => {
    const { sent } = stubScreen(["manager"], {
      lists: { "": { items: [customer("Kowal Agro"), customer("Nowak Farma")] } },
      reassign: reply,
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await choose(user, ["Kowal Agro"], "Bogdan Przykładowy");
    await settle();
    const readsBefore = listReads(sent);

    await user.click(openButton());
    const dialog = await screen.findByRole("dialog", { name: TITLE });
    await user.click(within(dialog).getByRole("button", { name: CONFIRM }));

    expect(await screen.findByRole("alert")).toHaveTextContent(text);
    expect(screen.queryByText(/Przekazano klientów/)).not.toBeInTheDocument();
    expect(posts(sent)).toHaveLength(1);
    await settle();
    expect(listReads(sent)).toBe(readsBefore);
    expect(checkbox("Kowal Agro")).toBeChecked();
  });

  it("edge: a double click on confirm sends one request", async () => {
    const held = deferred<ReassignReply>();
    const { sent } = stubScreen(["manager"], {
      lists: { "": { items: [customer("Kowal Agro")] } },
      reassign: () => held.promise,
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await choose(user, ["Kowal Agro"], "Anna Testowa");

    await user.click(openButton());
    const dialog = await screen.findByRole("dialog", { name: TITLE });
    await user.dblClick(within(dialog).getByRole("button", { name: CONFIRM }));
    const again = screen.queryByRole("button", { name: OPEN_DIALOG });
    if (again !== null && !(again as HTMLButtonElement).disabled) {
      await user.click(again);
      const reopened = screen.queryByRole("dialog", { name: TITLE });
      if (reopened !== null) {
        await user.click(within(reopened).getByRole("button", { name: CONFIRM }));
      }
    }
    held.resolve({ status: 204 });

    expect(await screen.findByText(REASSIGNED(1))).toBeVisible();
    expect(posts(sent)).toHaveLength(1);
  });
});

describe("K-07 edges", () => {
  it("a customer name with markup is rendered as text in the dialog", async () => {
    const markup = '<b>Ferma</b><img src="x" onerror="alert(1)">';
    stubScreen(["manager"], { lists: { "": { items: [customer(markup)] } } });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await choose(user, [markup], "Anna Testowa");

    await user.click(openButton());

    const dialog = await screen.findByRole("dialog", { name: TITLE });
    expect(dialog).toHaveAccessibleDescription(CONSEQUENCE(markup, "Anna Testowa"));
    expect(dialog.querySelector("b, img")).toBeNull();
  });

  it("an empty rep list disables confirm", async () => {
    const { sent } = stubScreen(["manager"], {
      reps: [],
      lists: { "": { items: [customer("Kowal Agro")] } },
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await user.click(await screen.findByRole("checkbox", { name: "Zaznacz: Kowal Agro" }));
    await settle();

    const select = await targetSelect();
    expect(within(select).getAllByRole("option").map((option) => option.textContent)).toEqual([
      "Wybierz handlowca",
    ]);
    expect(openButton()).toBeDisabled();
    expect(posts(sent)).toEqual([]);
  });

  it("exactly one customer can be selected and is sent alone", async () => {
    const kowal = customer("Kowal Agro");
    const { sent } = stubScreen(["manager"], {
      lists: { "": { items: [kowal, customer("Nowak Farma")] } },
      reassign: { status: 204 },
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await choose(user, ["Kowal Agro"], "Bogdan Przykładowy");

    await user.click(openButton());
    const dialog = await screen.findByRole("dialog", { name: TITLE });
    expect(dialog).toHaveAccessibleDescription(CONSEQUENCE("Kowal Agro", "Bogdan Przykładowy"));
    await user.click(within(dialog).getByRole("button", { name: CONFIRM }));

    expect(await screen.findByText(REASSIGNED(1))).toBeVisible();
    const expected: ReassignmentInput = { customer_ids: [kowal.id], target: BOGDAN.subject };
    expect(posts(sent)).toEqual([{ method: "POST", url: REASSIGN_URL, body: expected }]);
  });

  it("500 selected customers can be confirmed; selecting more than 500 disables confirm", async () => {
    const many = Array.from({ length: 501 }, (_, index) => customer(`Klient ${String(index + 1)}`));
    stubScreen(["manager"], { lists: { "": { items: many } } });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    // Queried by text and label, not by role: computing 501 accessible names in jsdom takes seconds.
    // EKO-1-44: text that must be present is looked for only in the kind of element that carries
    // it, not in every element of the 501 rows; the absence below still searches the whole document.
    await screen.findByText("Klient 501", { selector: "a" });
    const select = await targetSelect();
    await waitFor(() => {
      expect(within(select).getByRole("option", { name: "Anna Testowa" })).toBeInTheDocument();
    });
    await user.selectOptions(select, "Anna Testowa");

    // A-04: the whole list is selected at once, as 500 single clicks would be in practice.
    await user.click(screen.getByLabelText("Zaznacz wszystkich na liście"));

    expect(screen.getByText("Zaznaczeni klienci: 501", { selector: ".toolbar span" })).toBeVisible();
    expect(screen.getByText(OPEN_DIALOG, { selector: "button" })).toBeDisabled();
    expect(screen.getByText("Naraz możesz przekazać najwyżej 500 klientów.", { selector: "small" })).toBeVisible();

    await user.click(screen.getByLabelText("Zaznacz: Klient 501"));

    expect(screen.getByText("Zaznaczeni klienci: 500", { selector: ".toolbar span" })).toBeVisible();
    expect(screen.getByText(OPEN_DIALOG, { selector: "button" })).toBeEnabled();
    expect(screen.queryByText("Naraz możesz przekazać najwyżej 500 klientów.")).toBeNull();
  });

  it("A-04: 'select all' selects every listed customer and, once all are selected, clears them", async () => {
    stubScreen(["manager"], {
      lists: { "": { items: [customer("Kowal Agro"), customer("Nowak Farma")] } },
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    const all = await screen.findByRole("checkbox", { name: "Zaznacz wszystkich na liście" });

    await user.click(all);
    expect(checkbox("Kowal Agro")).toBeChecked();
    expect(checkbox("Nowak Farma")).toBeChecked();
    expect(all).toBeChecked();

    await user.click(all);
    expect(checkbox("Kowal Agro")).not.toBeChecked();
    expect(checkbox("Nowak Farma")).not.toBeChecked();
  });

  it("archived customers can be selected and reassigned (C-1 A)", async () => {
    const stored = customer("Stary Sad", true);
    const { sent } = stubScreen(["manager"], {
      lists: { "": { items: [customer("Kowal Agro")] }, archived: { items: [stored] } },
      reassign: { status: 204 },
    });
    const user = userEvent.setup({ delay: null });
    mountScreen();
    await screen.findByRole("link", { name: "Kowal Agro" });
    await user.click(
      within(screen.getByRole("group", { name: "Status klienta" })).getByRole("button", {
        name: "Archiwum",
      }),
    );
    await choose(user, ["Stary Sad"], "Anna Testowa");

    await user.click(openButton());
    const dialog = await screen.findByRole("dialog", { name: TITLE });
    await user.click(within(dialog).getByRole("button", { name: CONFIRM }));

    expect(await screen.findByText(REASSIGNED(1))).toBeVisible();
    const expected: ReassignmentInput = { customer_ids: [stored.id], target: ANNA.subject };
    expect(posts(sent)).toEqual([{ method: "POST", url: REASSIGN_URL, body: expected }]);
  });

  it("a session holding `rep` and `manager` sees the control", async () => {
    stubScreen(["rep", "manager"], { lists: { "": { items: [customer("Kowal Agro")] } } });
    mountScreen();

    await screen.findByRole("link", { name: "Kowal Agro" });
    expect(checkbox("Kowal Agro")).toBeVisible();
    expect(await targetSelect()).toBeVisible();
    expect(openButton()).toBeVisible();
  });
});

describe("K-07 contrast: a session holding only `rep`", () => {
  it("shows no selection control and no dialog, and sends no request to /api/reps", async () => {
    const { sent } = stubScreen(["rep"], { lists: { "": { items: [customer("Kowal Agro")] } } });
    mountScreen();

    await screen.findByRole("link", { name: "Kowal Agro" });
    await settle();

    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: SELECT_TARGET })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: OPEN_DIALOG })).not.toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sent.filter((request) => request.url === REPS_URL)).toEqual([]);
    expect(posts(sent)).toEqual([]);
  });
});
