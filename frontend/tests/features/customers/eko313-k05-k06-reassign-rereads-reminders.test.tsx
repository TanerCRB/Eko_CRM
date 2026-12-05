import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import type { CustomerList } from "../../../src/api/customers";
import { pageNavigation } from "../../../src/api/navigation";
import type { RepList } from "../../../src/api/reps";
import { RemindersProvider } from "../../../src/features/actions/RemindersProvider";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { action } from "../../support/actions-http";
import { REMINDERS_URL, deferredReply, reminders, type AppReply } from "../../support/reminders-http";

// EKO-3-13 K-05 and K-06 (G-2 B): every reassignment the server accepted (204) reads the reminders
// again, whatever the caller's roles and whoever the customers and the target are; one the server
// refused or that failed reads nothing. Staff and customer names are invented (ADR-0005).

const REPS_URL = "/api/reps";
const REASSIGN_URL = "/api/customers/reassign";
const CALLER = "synthetic-caller-0313";
const P = { subject: "synthetic-rep-0313p", name: "Piotr Pierwszy" };
const Q = { subject: "synthetic-rep-0313q", name: "Quentin Drugi" };
const CALLER_REP = { subject: CALLER, name: "Maria Kierownik" };
const OPEN_DIALOG = "Przekaż zaznaczonych klientów";
const CONFIRM = "Przekaż klientów";
const SELECT_TARGET = "Nowy opiekun";

const KOWAL = {
  id: "7a8b9c0d-0000-4000-8000-000000031301",
  name: "Kowal Agro",
  country: "PL" as const,
  archived: false,
};

const due = action({ description: "Zaległy telefon do Kowala" });

type Reply = { status: 204 } | { status: 403 | 404 | 422 | 500; body: unknown } | "network";

beforeAll(async () => {
  await import("../../../src/features/Klienci");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function stub(reassign: () => Promise<Reply>, remindersReply: () => Promise<AppReply>) {
  const calls: { method: string; url: string }[] = [];
  const json = (payload: unknown, status = 200) =>
    new Response(JSON.stringify(payload), {
      status,
      headers: { "content-type": "application/json" },
    });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const href = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const method = init?.method ?? "GET";
      calls.push({ method, url: href });
      const path = new URL(href, "http://spa.test").pathname;
      if (method === "GET" && path === REMINDERS_URL) {
        const reply = await remindersReply();
        return new Response("raw" in reply ? reply.raw : JSON.stringify(reply.body), {
          status: reply.status,
          headers: { "content-type": "application/json" },
        });
      }
      if (method === "GET" && path === REPS_URL) {
        const reps: RepList = { items: [CALLER_REP, P, Q] };
        return json(reps);
      }
      if (method === "GET" && path === "/api/customers") {
        const list: CustomerList = { items: [KOWAL] };
        return json(list);
      }
      if (method === "POST" && path === REASSIGN_URL) {
        const reply = await reassign();
        if (reply === "network") {
          throw new TypeError("network down");
        }
        return reply.status === 204 ? new Response(null, { status: 204 }) : json(reply.body, reply.status);
      }
      throw new Error(`Unexpected request ${method} ${href}`);
    }),
  );
  return {
    calls,
    reads: () => calls.filter((c) => c.method === "GET" && c.url === REMINDERS_URL).length,
    posts: () => calls.filter((c) => c.method === "POST").length,
  };
}

async function open(roles: SessionInfo["roles"], target: string) {
  const session: SessionInfo = { subject: CALLER, name: "Maria Kierownik", roles };
  window.history.replaceState(null, "", "/klienci");
  render(
    <SessionContext value={session}>
      <RemindersProvider>
        <App />
      </RemindersProvider>
    </SessionContext>,
  );
  const user = userEvent.setup({ delay: null });
  await user.click(await screen.findByRole("checkbox", { name: "Zaznacz: Kowal Agro" }));
  const select = await screen.findByRole("combobox", { name: SELECT_TARGET });
  await waitFor(() => {
    expect(within(select).getByRole("option", { name: target })).toBeInTheDocument();
  });
  await user.selectOptions(select, target);
  return user;
}

async function confirm(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: OPEN_DIALOG }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: CONFIRM }));
}

function badge(): string | null {
  const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });
  return (
    within(navigation).getByRole("link", { name: "Pulpit" }).querySelector(".nav-badge")
      ?.textContent ?? null
  );
}

async function settle() {
  await act(async () => {
    await new Promise((done) => setTimeout(done, 30));
  });
}

function served(...replies: AppReply[]): () => Promise<AppReply> {
  let index = 0;
  return () => {
    const reply = replies[Math.min(index, replies.length - 1)];
    index += 1;
    return Promise.resolve(reply ?? reminders());
  };
}

const callers: [string, SessionInfo["roles"]][] = [
  ["rep and manager (K-05)", ["rep", "manager"]],
  ["manager alone (K-06)", ["manager"]],
];
const targets: [string, string][] = [
  ["to the caller", CALLER_REP.name],
  ["away from the caller to another rep", P.name],
  ["between two other owners", Q.name],
];

describe.each(callers)("K-05/K-06: an accepted reassignment re-reads the reminders — %s", (_label, roles) => {
  it.each(targets)("%s: one more reminders read, the badge and the list show the second answer", async (_t, target) => {
    const { reads } = stub(() => Promise.resolve({ status: 204 }), served(reminders(due), reminders()));
    const user = await open(roles, target);
    await vi.waitFor(() => {
      expect(badge()).toBe("1");
    });
    expect(reads()).toBe(1);

    await confirm(user);

    await vi.waitFor(() => {
      expect(badge()).toBeNull();
    });
    expect(reads()).toBe(2);
    await settle();
    expect(reads()).toBe(2);
  });

  const refusals: [string, Reply][] = [
    ["403", { status: 403, body: { detail: "x" } }],
    ["422", { status: 422, body: { detail: [] } }],
    ["404", { status: 404, body: { detail: "x" } }],
    ["500", { status: 500, body: { detail: "x" } }],
    ["a network error", "network"],
  ];
  it.each(refusals)("answered %s: no reminders read, the badge keeps the first answer", async (_name, reply) => {
    const { reads, posts } = stub(() => Promise.resolve(reply), served(reminders(due), reminders()));
    const user = await open(roles, P.name);
    await vi.waitFor(() => {
      expect(badge()).toBe("1");
    });

    await confirm(user);

    await vi.waitFor(() => {
      expect(posts()).toBe(1);
    });
    await settle();
    expect(reads()).toBe(1);
    expect(badge()).toBe("1");
  });
});

describe("K-05 edges", () => {
  it("a second confirm while the first is in flight sends one reassignment and at most one extra read", async () => {
    const gate = deferredReply();
    const { reads, posts } = stub(
      async () => {
        await gate.promise;
        return { status: 204 };
      },
      served(reminders(due), reminders()),
    );
    const user = await open(["rep", "manager"], P.name);
    await vi.waitFor(() => {
      expect(badge()).toBe("1");
    });
    await confirm(user);
    expect(screen.getByRole("button", { name: OPEN_DIALOG })).toBeDisabled();
    gate.resolve({ status: 200, body: { count: 0, items: [] } }); // value unused: only releases the held POST
    await vi.waitFor(() => {
      expect(badge()).toBeNull();
    });
    await settle();
    expect(posts()).toBe(1);
    expect(reads()).toBeLessThanOrEqual(2);
  });

  it("a reminders read still in flight when the reassignment is accepted does not overwrite the later read's answer", async () => {
    const slow = deferredReply();
    let n = 0;
    const { reads } = stub(
      () => Promise.resolve({ status: 204 }),
      () => {
        n += 1;
        return n === 1 ? slow.promise : Promise.resolve(reminders());
      },
    );
    const user = await open(["rep", "manager"], P.name);
    await vi.waitFor(() => {
      expect(reads()).toBe(1);
    });
    await confirm(user);
    await vi.waitFor(() => {
      expect(reads()).toBe(2);
    });
    slow.resolve(reminders(due));
    await settle();
    expect(badge()).toBeNull();
  });
});

// QA (EKO-3-13 K-07): the requests a confirm makes, by method and path, are exactly the
// reassignment, the reminders read and the customer list's own re-read (EKO-3-07) when accepted,
// and the reassignment alone when refused; no other host is ever called. Without this the K-05 and
// K-06 cases above let an extra request through (QA mutation M-EKO-3-13-F05).
function requestsFrom(calls: { method: string; url: string }[], from: number): string[] {
  return calls
    .slice(from)
    .map(({ method, url }) => {
      const parsed = new URL(url, "http://spa.test");
      return `${method} ${parsed.origin === "http://spa.test" ? parsed.pathname : url}`;
    })
    .sort();
}

describe.each(callers)("K-07 (QA): a reassignment requests nothing but its own and the reads — %s", (_label, roles) => {
  it.each(targets)("accepted, %s: the reassignment, one reminders read and the list re-read, nothing else", async (_t, target) => {
    const { calls, reads } = stub(() => Promise.resolve({ status: 204 }), served(reminders(due), reminders()));
    const user = await open(roles, target);
    await vi.waitFor(() => {
      expect(badge()).toBe("1");
    });
    const from = calls.length;

    await confirm(user);

    await vi.waitFor(() => {
      expect(badge()).toBeNull();
    });
    await settle();
    expect(reads()).toBe(2);
    expect(requestsFrom(calls, from)).toEqual(
      ["GET /api/customers", `GET ${REMINDERS_URL}`, `POST ${REASSIGN_URL}`].sort(),
    );
  });

  it("refused 403: the reassignment alone, nothing else", async () => {
    const { calls, posts } = stub(
      () => Promise.resolve({ status: 403, body: { detail: "x" } }),
      served(reminders(due), reminders()),
    );
    const user = await open(roles, P.name);
    await vi.waitFor(() => {
      expect(badge()).toBe("1");
    });
    const from = calls.length;

    await confirm(user);

    await vi.waitFor(() => {
      expect(posts()).toBe(1);
    });
    await settle();
    expect(requestsFrom(calls, from)).toEqual([`POST ${REASSIGN_URL}`]);
  });
});
