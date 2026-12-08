import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, type MockInstance, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import {
  type CalendarReply,
  deferredReply,
  inOrder,
  LINK_START_URL,
  LINK_URL,
  linkState,
  openApp,
  problem,
  statusReads,
} from "../../support/calendar-link-http";

// EKO-5-01 (ACC-2; ADR-0006 *Who links*, *When a stored token is deleted*; K-05 outcomes): the
// Google Calendar screen shows the caller's own link status, starts a link or a relink by opening
// the start answer's address, and unlinks with the outcome the server reports. One click sends
// one request; an address outside https is never opened.

const SCREEN = "/kalendarz-google";
const NOTICE = "Połącz ponownie Kalendarz Google";
const AUTH_URL = "https://accounts.example.test/o/oauth2/auth?state=s-1";

let close: (() => void) | undefined;

// The lazy destination is loaded once up front, so no test's first wait pays for the import.
beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
});
let assign: MockInstance<(url: string) => void>;

beforeEach(() => {
  assign = vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// The app's own main area, once the session gate has handed over to it (the gate has its own).
async function appMain(): Promise<HTMLElement> {
  await screen.findByRole("heading", { level: 1 });
  return screen.getByRole("main");
}

async function open(...args: Parameters<typeof openApp>) {
  const app = openApp(...args);
  close = app.unmount;
  return { ...app, user: userEvent.setup({ delay: null }), main: await appMain() };
}

const started: CalendarReply = { status: 200, body: { consent_url: AUTH_URL } };

function posts(calls: ReturnType<typeof openApp>["calls"], url: string) {
  return calls.filter((call) => call.method === "POST" && call.url === url);
}

function deletes(calls: ReturnType<typeof openApp>["calls"]) {
  return calls.filter((call) => call.method === "DELETE" && call.url === LINK_URL);
}

// EKO-1-42 C-1 A (C-2 A): the welcome panel's link moved to a rep's navigation item.
describe("the navigation leads a rep to the Google Calendar screen", () => {
  it("the Kalendarz Google item in the main navigation opens it, and is the only such link", async () => {
    const { user } = await open("/", linkState("not_linked"));
    const navigation = screen.getByRole("navigation", { name: "Nawigacja główna" });

    expect(screen.getAllByRole("link", { name: "Kalendarz Google" })).toHaveLength(1);
    await user.click(within(navigation).getByRole("link", { name: "Kalendarz Google" }));

    expect(await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" })).toBeVisible();
    expect(window.location.pathname).toBe(SCREEN);
  });
});

describe("link and relink", () => {
  it.each([
    ["not_linked", "Nie połączono", "Połącz z Google"],
    ["access_lost", "Dostęp wygasł lub został cofnięty", "Połącz ponownie"],
    ["linked", "Połączono", "Połącz ponownie"],
  ] as const)("with %s the screen says so and its button opens the start answer's address", async (status, label, button) => {
    const { calls, user, main } = await open(SCREEN, linkState(status), {
      routes: { [`POST ${LINK_START_URL}`]: started },
    });

    expect(await within(main).findByText(label)).toBeVisible();
    await user.click(within(main).getByRole("button", { name: button }));

    await waitFor(() => {
      expect(assign).toHaveBeenCalledExactlyOnceWith(AUTH_URL);
    });
    expect(posts(calls, LINK_START_URL).map((call) => call.body)).toEqual([{}]);
  });

  it("a double click sends one start", async () => {
    const answer = deferredReply();
    const { calls, user, main } = await open(SCREEN, linkState("not_linked"), {
      routes: { [`POST ${LINK_START_URL}`]: () => answer.promise },
    });
    const button = await within(main).findByRole("button", { name: "Połącz z Google" });

    await user.dblClick(button);
    answer.resolve(started);

    await waitFor(() => {
      expect(assign).toHaveBeenCalledTimes(1);
    });
    expect(posts(calls, LINK_START_URL)).toHaveLength(1);
  });

  it.each([
    [
      "a pending revocation",
      problem(409, "try again later"),
      "Trwa jeszcze cofanie poprzedniego dostępu do Google. Spróbuj ponownie za kilka minut.",
    ],
    ["503", problem(503, "temporarily unavailable"), "Google jest teraz niedostępny. Spróbuj ponownie później."],
    ["500", problem(500, "internal error"), "Nie udało się połączyć Kalendarza Google."],
    [
      "an address that is not https",
      { status: 200, body: { consent_url: "javascript:alert(1)" } } as const,
      "Nie udało się połączyć Kalendarza Google.",
    ],
    ["an answer outside the contract", { status: 200, raw: "{}" } as const, "Nie udało się połączyć Kalendarza Google."],
  ])("a start refused with %s says so, opens nothing and can be tried again", async (_label, reply, message) => {
    const { user, main } = await open(SCREEN, linkState("not_linked"), {
      routes: { [`POST ${LINK_START_URL}`]: reply },
    });

    await user.click(await within(main).findByRole("button", { name: "Połącz z Google" }));

    expect(await within(main).findByText(message)).toBeVisible();
    expect(assign).not.toHaveBeenCalled();
    expect(within(main).getByRole("button", { name: "Połącz z Google" })).toBeEnabled();
  });
});

// R-01: a started link leaves this page for Google. Back can restore the page from the
// back/forward cache with its memory intact, and the start must be offered again then.
describe("coming back from the provider's page", () => {
  function pageShow(persisted: boolean) {
    const event = new Event("pageshow");
    Object.defineProperty(event, "persisted", { value: persisted });
    act(() => {
      window.dispatchEvent(event);
    });
  }

  it("a page restored from the back/forward cache offers the start again", async () => {
    const { calls, user, main } = await open(SCREEN, linkState("not_linked"), {
      routes: { [`POST ${LINK_START_URL}`]: started },
    });
    const button = await within(main).findByRole("button", { name: "Połącz z Google" });
    await user.click(button);
    await waitFor(() => {
      expect(assign).toHaveBeenCalledTimes(1);
    });
    expect(button).toBeDisabled();

    pageShow(true);

    expect(button).toBeEnabled();
    await user.click(button);
    await waitFor(() => {
      expect(assign).toHaveBeenCalledTimes(2);
    });
    expect(posts(calls, LINK_START_URL)).toHaveLength(2);
  });

  it("contrast: a pageshow that is not a restore changes nothing", async () => {
    const { calls, user, main } = await open(SCREEN, linkState("not_linked"), {
      routes: { [`POST ${LINK_START_URL}`]: started },
    });
    const button = await within(main).findByRole("button", { name: "Połącz z Google" });
    await user.click(button);
    await waitFor(() => {
      expect(assign).toHaveBeenCalledTimes(1);
    });

    pageShow(false);

    expect(button).toBeDisabled();
    await user.click(button);
    expect(posts(calls, LINK_START_URL)).toHaveLength(1);
  });
});

describe("unlink", () => {
  it.each([
    ["withdrawn", "Rozłączono Kalendarz Google. Dostęp w Google został cofnięty."],
    [
      "pending",
      "Rozłączono Kalendarz Google. Cofnięcie dostępu w Google zostanie dokończone automatycznie.",
    ],
    [
      "remove_by_hand",
      "Rozłączono Kalendarz Google. Usuń dostęp Eko CRM ręcznie w ustawieniach swojego konta Google.",
    ],
  ] as const)("an unlink answered %s says so and the screen reads 'not linked' again", async (access, message) => {
    let unlinked = false;
    const { calls, user, main } = await open(
      SCREEN,
      () => Promise.resolve(linkState(unlinked ? "not_linked" : "linked")),
      {
        routes: {
          [`DELETE ${LINK_URL}`]: () => {
            unlinked = true;
            return Promise.resolve({ status: 200, body: { status: "not_linked", access } });
          },
        },
      },
    );
    const button = await within(main).findByRole("button", { name: "Rozłącz" });
    const before = statusReads(calls);

    await user.click(button);

    expect(await within(main).findByText(message)).toBeVisible();
    expect(await within(main).findByText("Nie połączono")).toBeVisible();
    expect(deletes(calls)).toHaveLength(1);
    expect(deletes(calls)[0]?.body).toBeUndefined();
    expect(statusReads(calls)).toBeGreaterThan(before);
    expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
  });

  it("an access-lost link can be unlinked too, leaving the rep 'not linked' (K-05 edge)", async () => {
    let unlinked = false;
    const { calls, user, main } = await open(
      SCREEN,
      () => Promise.resolve(linkState(unlinked ? "not_linked" : "access_lost")),
      {
        routes: {
          [`DELETE ${LINK_URL}`]: () => {
            unlinked = true;
            return Promise.resolve({ status: 200, body: { status: "not_linked", access: "withdrawn" } });
          },
        },
      },
    );

    await user.click(await within(main).findByRole("button", { name: "Rozłącz" }));

    expect(await within(main).findByText("Nie połączono")).toBeVisible();
    expect(deletes(calls)).toHaveLength(1);
    await waitFor(() => {
      expect(screen.queryByRole("region", { name: NOTICE })).toBeNull();
    });
  });

  it("contrast: with no link there is nothing to unlink", async () => {
    const { main } = await open(SCREEN, linkState("not_linked"));

    expect(await within(main).findByText("Nie połączono")).toBeVisible();
    expect(within(main).queryByRole("button", { name: "Rozłącz" })).toBeNull();
  });

  // R-02: a failed answer does not say the unlink did not happen, so the status is read again.
  it("an unlink answered 503 whose next status read is 'not linked' shows not linked and the failure", async () => {
    let asked = false;
    const { calls, user, main } = await open(
      SCREEN,
      () => Promise.resolve(linkState(asked ? "not_linked" : "linked")),
      {
        routes: {
          [`DELETE ${LINK_URL}`]: () => {
            asked = true;
            return Promise.resolve(problem(503, "temporarily unavailable"));
          },
        },
      },
    );
    const before = statusReads(calls);

    await user.click(await within(main).findByRole("button", { name: "Rozłącz" }));

    expect(await within(main).findByText("Nie połączono")).toBeVisible();
    expect(within(main).getByText("Nie udało się rozłączyć. Spróbuj ponownie.")).toBeVisible();
    expect(within(main).queryByRole("button", { name: "Rozłącz" })).toBeNull();
    expect(statusReads(calls)).toBeGreaterThan(before);
  });

  it("contrast: an unlink answered 503 whose status still reads 'linked' keeps Rozłącz", async () => {
    const { calls, user, main } = await open(SCREEN, linkState("linked"), {
      routes: { [`DELETE ${LINK_URL}`]: problem(503, "temporarily unavailable") },
    });
    const before = statusReads(calls);

    await user.click(await within(main).findByRole("button", { name: "Rozłącz" }));

    expect(await within(main).findByText("Nie udało się rozłączyć. Spróbuj ponownie.")).toBeVisible();
    await waitFor(() => {
      expect(statusReads(calls)).toBeGreaterThan(before);
    });
    expect(within(main).getByText("Połączono")).toBeVisible();
    expect(within(main).getByRole("button", { name: "Rozłącz" })).toBeEnabled();
  });

  it("a double click sends one unlink", async () => {
    const answer = deferredReply();
    const { calls, user, main } = await open(SCREEN, linkState("linked"), {
      routes: { [`DELETE ${LINK_URL}`]: () => answer.promise },
    });

    await user.dblClick(await within(main).findByRole("button", { name: "Rozłącz" }));
    answer.resolve({ status: 200, body: { status: "not_linked", access: "withdrawn" } });

    expect(await within(main).findByText(/Rozłączono Kalendarz Google/)).toBeVisible();
    expect(deletes(calls)).toHaveLength(1);
  });

  it.each([
    ["500", problem(500, "internal error")],
    ["a network failure", "network-error" as const],
    ["an answer outside the contract", { status: 200, raw: '{"status":"not_linked"}' } as const],
  ])("an unlink failing with %s says it failed and claims no unlink", async (_label, reply) => {
    const { user, main } = await open(SCREEN, linkState("linked"), {
      routes: { [`DELETE ${LINK_URL}`]: reply },
    });

    await user.click(await within(main).findByRole("button", { name: "Rozłącz" }));

    expect(await within(main).findByText("Nie udało się rozłączyć. Spróbuj ponownie.")).toBeVisible();
    expect(within(main).queryByText(/Rozłączono/)).toBeNull();
    expect(within(main).getByRole("button", { name: "Rozłącz" })).toBeEnabled();
  });
});

describe("the screen's own status read", () => {
  it("a failed read is a visible load error with a retry, never 'not linked'", async () => {
    const { calls, user, main } = await open(SCREEN, inOrder(problem(500, "internal error"), problem(500, "internal error"), linkState("linked")));

    expect(await within(main).findByText("Nie udało się wczytać stanu połączenia.")).toBeVisible();
    expect(within(main).queryByText("Nie połączono")).toBeNull();
    const before = statusReads(calls);

    await user.click(within(main).getByRole("button", { name: "Spróbuj ponownie" }));

    expect(await within(main).findByText("Połączono")).toBeVisible();
    expect(statusReads(calls)).toBeGreaterThan(before);
  });
});
