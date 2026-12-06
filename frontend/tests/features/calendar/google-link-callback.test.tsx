import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  type CalendarReply,
  deferredReply,
  inOrder,
  LINK_COMPLETE_URL,
  LINK_START_URL,
  linkCalls,
  linkState,
  openApp,
  problem,
  SESSION_URL,
  stubCalendarApp,
} from "../../support/calendar-link-http";
import { mount } from "../../../src/mount";
import { act } from "@testing-library/react";

// EKO-5-01 K-06 (SPA half; ADR-0006 *Binding*, step 3) and the K-01 "consent refused" edge: the
// callback page takes `code` and `state` out of the address bar before it sends the completion,
// sends it once under StrictMode, keeps neither in any URL, history entry, browser storage or
// console line, and renders the provider's error text as text. Without both values, or with
// `error`, it sends nothing and offers a retry. Marker values only (ADR-0005).

const CODE = "code-marker-4f9a1c";
const STATE = "state-marker-b72e05";
const CALLBACK = "/google-link/callback";
const CALLBACK_HREF = `${CALLBACK}?state=${STATE}&code=${CODE}&scope=x&authuser=0`;
const NOTICE = "Połącz ponownie Kalendarz Google";
const DID_NOT_HAPPEN = "Nie połączono Kalendarza Google.";

let close: (() => void) | undefined;

// The lazy destination is loaded once up front, so no test's first wait pays for the import.
beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
});
let assign: MockInstance<(url: string) => void>;
const consoleLines: string[] = [];

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
  consoleLines.length = 0;
  for (const level of ["log", "info", "warn", "error", "debug"] as const) {
    vi.spyOn(console, level).mockImplementation((...parts: unknown[]) => {
      consoleLines.push(parts.map((part) => String(part)).join(" "));
    });
  }
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(...args: Parameters<typeof openApp>) {
  const app = openApp(...args);
  close = app.unmount;
  return app;
}

function completions(calls: ReturnType<typeof openApp>["calls"]) {
  return calls.filter((call) => call.method === "POST" && call.url === LINK_COMPLETE_URL);
}

function expectNoTrace() {
  expect(window.location.href).not.toContain(CODE);
  expect(window.location.href).not.toContain(STATE);
  expect(window.location.search).toBe("");
  expect(window.localStorage.length).toBe(0);
  expect(window.sessionStorage.length).toBe(0);
  expect(document.cookie).not.toContain(CODE);
  for (const line of consoleLines) {
    expect(line).not.toContain(CODE);
    expect(line).not.toContain(STATE);
  }
}

const LINKED: CalendarReply = linkState("linked");

describe("K-06: the callback page replaces the location, then completes once", () => {
  it("the address bar holds no code or state when the completion leaves", async () => {
    const { calls } = open(CALLBACK_HREF, linkState("not_linked"), {
      routes: { [`POST ${LINK_COMPLETE_URL}`]: LINKED },
    });

    expect(await screen.findByText("Kalendarz Google został połączony.")).toBeVisible();
    const [only, ...rest] = completions(calls);
    expect(rest).toEqual([]);
    expect(only?.body).toEqual({ code: CODE, state: STATE });
    expect(only?.addressBar).toBe(`${window.location.origin}${CALLBACK}`);
    expectNoTrace();
  });

  it("replaces the history entry instead of adding one, so going back finds no code", async () => {
    window.history.replaceState(null, "", "/");
    window.history.pushState(null, "", CALLBACK_HREF);
    const length = window.history.length;
    const stub = stubCalendarApp({
      [`GET ${SESSION_URL}`]: { status: 200, body: { subject: "s-1", name: "A", roles: ["rep"] } },
      "GET /api/calendar-link": linkState("not_linked"),
      "GET /api/reminders": { status: 200, body: { count: 0, items: [] } },
      [`POST ${LINK_COMPLETE_URL}`]: LINKED,
    });
    document.body.innerHTML = '<div id="root"></div>';
    act(() => {
      const unmount = mount(document);
      close = () => {
        act(() => {
          unmount();
        });
      };
    });

    expect(await screen.findByText("Kalendarz Google został połączony.")).toBeVisible();
    expect(window.history.length).toBe(length);
    expect(completions(stub.calls)).toHaveLength(1);
    window.history.back();
    await waitFor(() => {
      expect(window.location.pathname).toBe("/");
    });
    expect(window.location.search).toBe("");
    window.history.forward();
    await waitFor(() => {
      expect(window.location.pathname).toBe(CALLBACK);
    });
    expect(window.location.search).toBe("");
  });

  it("under StrictMode sends exactly one completion, and a remount shows no error", async () => {
    const answer = deferredReply();
    const { calls } = open(CALLBACK_HREF, linkState("not_linked"), {
      routes: { [`POST ${LINK_COMPLETE_URL}`]: () => answer.promise },
    });

    await waitFor(() => {
      expect(completions(calls)).toHaveLength(1);
    });
    answer.resolve(LINKED);
    expect(await screen.findByText("Kalendarz Google został połączony.")).toBeVisible();
    expect(completions(calls)).toHaveLength(1);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(DID_NOT_HAPPEN)).toBeNull();
  });

  it("a session that expired on the way back is sent to login with no code in return_to", async () => {
    const { calls } = open(CALLBACK_HREF, linkState("not_linked"), {
      routes: { [`GET ${SESSION_URL}`]: problem(401, "not authenticated") },
    });

    await waitFor(() => {
      expect(assign).toHaveBeenCalledExactlyOnceWith(
        `/api/auth/login?return_to=${encodeURIComponent(CALLBACK)}`,
      );
    });
    expect(completions(calls)).toEqual([]);
    expectNoTrace();
  });

  it("after linking, a notice shown for a lost link goes", async () => {
    open(CALLBACK_HREF, inOrder(linkState("access_lost"), linkState("access_lost"), linkState("linked")), {
      routes: { [`POST ${LINK_COMPLETE_URL}`]: LINKED },
    });

    expect(await screen.findByText("Kalendarz Google został połączony.")).toBeVisible();
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
    });
  });
});

describe("K-06 and K-01: a callback without both values, or with an error, sends nothing", () => {
  it.each([
    ["consent refused", `${CALLBACK}?error=access_denied&state=${STATE}`],
    ["no code", `${CALLBACK}?state=${STATE}`],
    ["no state", `${CALLBACK}?code=${CODE}`],
    ["an empty code", `${CALLBACK}?code=&state=${STATE}`],
    ["nothing at all (a reload of the cleaned page)", CALLBACK],
  ])("%s: no completion, a failure with no value in it and a retry", async (_label, href) => {
    const { calls } = open(href, linkState("not_linked"), {
      routes: {
        [`POST ${LINK_START_URL}`]: {
          status: 200,
          body: { consent_url: "https://accounts.example.test/auth?state=new" },
        },
      },
    });
    const user = userEvent.setup({ delay: null });

    await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" });
    const main = screen.getByRole("main");
    expect(await within(main).findByText(DID_NOT_HAPPEN)).toBeVisible();
    expect(main.textContent).not.toContain(CODE);
    expect(main.textContent).not.toContain(STATE);
    expect(main.textContent).not.toContain("access_denied");
    expect(linkCalls(calls).filter((call) => call.method !== "GET")).toEqual([]);
    expectNoTrace();

    await user.click(within(main).getByRole("button", { name: "Spróbuj ponownie" }));

    await waitFor(() => {
      expect(assign).toHaveBeenCalledExactlyOnceWith(
        "https://accounts.example.test/auth?state=new",
      );
    });
    expect(calls.filter((call) => call.method === "POST").map((call) => call.url)).toEqual([
      LINK_START_URL,
    ]);
  });

  // B-01: `error_description` is free text anyone can put into a link sent to a rep, so it is
  // never shown; the fixed message is chosen by the `error` code alone.
  it.each([
    ["access_denied", "Nie wyrażono zgody na dostęp do Kalendarza Google.", "Łączenie nie zostało dokończone. Możesz spróbować ponownie."],
    ["server_error", "Łączenie nie zostało dokończone. Możesz spróbować ponownie.", "Nie wyrażono zgody na dostęp do Kalendarza Google."],
    [null, "Łączenie nie zostało dokończone. Możesz spróbować ponownie.", "Nie wyrażono zgody na dostęp do Kalendarza Google."],
  ])("with error=%s the error_description is never shown, only the fixed message for the code", async (error, shown, notShown) => {
    const description = 'ATTACKER-TEXT-MARKER <img src=x onerror="window.__eko501=1"><b>Odmowa</b>';
    const query = new URLSearchParams({ error_description: description });
    if (error !== null) {
      query.set("error", error);
    }
    open(`${CALLBACK}?${query.toString()}`, linkState("not_linked"));

    await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" });
    const main = screen.getByRole("main");
    expect(await within(main).findByText(DID_NOT_HAPPEN)).toBeVisible();
    expect(within(main).getByText(shown)).toBeVisible();
    expect(within(main).queryByText(notShown)).toBeNull();
    expect(main.textContent).not.toContain("ATTACKER-TEXT-MARKER");
    expect(main.textContent).not.toContain("Odmowa");
    expect(main.textContent).not.toContain("Odpowiedź Google");
    expect(main.querySelector("img")).toBeNull();
    expect(main.querySelector("b")).toBeNull();
    expect((window as unknown as Record<string, unknown>)["__eko501"]).toBeUndefined();
  });
});

describe("the completion's refusals each say what happened and offer a retry", () => {
  it.each([
    ["link refused", problem(409, "link refused"), "Nie udało się połączyć Kalendarza Google."],
    [
      "try again later",
      problem(409, "try again later"),
      "Trwa jeszcze cofanie poprzedniego dostępu do Google. Spróbuj ponownie za kilka minut.",
    ],
    ["503", problem(503, "temporarily unavailable"), "Google jest teraz niedostępny. Spróbuj ponownie później."],
    ["a network failure", "network-error" as const, "Google jest teraz niedostępny. Spróbuj ponownie później."],
    ["500", problem(500, "internal error"), "Nie udało się połączyć Kalendarza Google."],
    ["an answer outside the contract", { status: 200, raw: '{"status":"maybe"}' } as const, "Nie udało się połączyć Kalendarza Google."],
  ])("%s", async (_label, reply, message) => {
    const { calls } = open(CALLBACK_HREF, linkState("not_linked"), {
      routes: { [`POST ${LINK_COMPLETE_URL}`]: reply },
    });

    await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" });
    const main = screen.getByRole("main");
    expect(await within(main).findByText(message)).toBeVisible();
    expect(within(main).getByRole("button", { name: "Spróbuj ponownie" })).toBeEnabled();
    expect(within(main).queryByText("Kalendarz Google został połączony.")).toBeNull();
    expect(completions(calls)).toHaveLength(1);
    expectNoTrace();
  });
});
