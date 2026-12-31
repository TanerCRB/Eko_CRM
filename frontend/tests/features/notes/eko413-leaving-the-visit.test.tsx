import { act, configure, render, renderHook, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { useLinkStart } from "../../../src/features/calendar/useLinkStart";
import { AccountPanel } from "../../../src/features/session/AccountPanel";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { messages } from "../../../src/i18n/pl";
import { navigateTo, useWaitingLeave } from "../../../src/routing/location";
import { mustAsk, useUnsavedText, waiveNextLeave } from "../../../src/routing/unsaved";
import { historyStep } from "../../support/customer-sheet";
import { addNote, ownNote, session, settle, VISIT_PATH, VISIT_URL } from "../../support/note-edits";
import {
  FARM_RECORD,
  noteList,
  OTHER_VISIT_ID,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
  type ReplySource,
} from "../../support/notes-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-13 (#349): leaving a visit's view with typed note text by the shell, by Back and Forward,
// and by a logout. Every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();
// The lazy visits screen can take longer than the default second on a loaded machine.
configure({ asyncUtilTimeout: 5_000 });

const NOTES = visitNotesUrl(VISIT_ID);
const OTHER_PATH = `/wizyty/${OTHER_VISIT_ID}`;
const LOGOUT = "POST /api/auth/logout";
const TYPED = "Wpisane i niezapisane";
const listed = ownNote("Rozmowa o nawozach.", "2026-11-20T09:15:00Z");
const assign = vi.fn();

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Klienci");
});

beforeEach(() => {
  assign.mockReset();
  vi.spyOn(pageNavigation, "assign").mockImplementation(assign);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const field = () => screen.getByRole("textbox", { name: /^Nowa notatka/ });
const button = (name: string) => screen.getByRole("button", { name });
const prompt = () => screen.queryByRole("dialog", { name: "Masz niezapisaną notatkę" });
const shownVisit = () => screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });

async function openVisit(routes: Record<string, ReplySource> = {}) {
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: { status: 200, body: visitOn("planned") },
    [`GET ${NOTES}`]: noteList(listed),
    [`GET /api/visits/${OTHER_VISIT_ID}`]: { status: 200, body: visitOn("planned", OTHER_VISIT_ID) },
    [`GET ${visitNotesUrl(OTHER_VISIT_ID)}`]: noteList(),
    "GET /api/customers": { status: 200, raw: JSON.stringify({ items: [] }) },
    ...routes,
  });
  const user = userEvent.setup({ delay: null });
  window.history.replaceState(null, "", VISIT_PATH);
  render(
    <SessionContext value={session()}>
      <App account={<AccountPanel session={session()} />} />
    </SessionContext>,
  );
  await shownVisit();
  await screen.findByRole("list", { name: "Notatki" });
  const type = async () => {
    await user.click(field());
    await user.paste(TYPED);
  };
  return { ...stub, user, type };
}

function reloadWarns(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

describe("the shell's own ways out", () => {
  it("a sidebar link asks; staying keeps the view and the text", async () => {
    const { user, type } = await openVisit();
    await type();

    await user.click(screen.getByRole("link", { name: "Klienci" }));
    expect(prompt()).toBeInTheDocument();
    await user.click(button("Zostań"));

    expect(window.location.pathname).toBe(VISIT_PATH);
    expect(field()).toHaveValue(TYPED);
  });

  it("on a phone, staying puts the focus on the menu button, not on the closed menu's link", async () => {
    vi.stubGlobal("matchMedia", () => ({
      matches: true,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    const { user, type } = await openVisit();
    await type();
    const menu = button(messages.toggleNavigation);
    await user.click(menu);

    await user.click(screen.getByRole("link", { name: "Klienci" }));
    await user.click(button("Zostań"));

    expect(menu).toHaveFocus();
    expect(menu).toHaveAttribute("aria-expanded", "false");
  });

  it("a refused 'Znajdź klienta' focuses no search on a later arrival; contrast: a confirmed one does", async () => {
    const { user, type } = await openVisit();
    await type();
    await user.click(button("Znajdź klienta"));
    await user.click(button("Zostań"));
    await user.clear(field());
    await user.click(screen.getByRole("link", { name: "Klienci" }));
    expect(await screen.findByRole("searchbox", { name: "Szukaj klientów" })).not.toHaveFocus();

    act(() => {
      navigateTo(VISIT_PATH);
    });
    await shownVisit();
    await type();
    await user.click(button("Znajdź klienta"));
    await user.click(button("Odrzuć tekst i wyjdź"));
    expect(await screen.findByRole("searchbox", { name: "Szukaj klientów" })).toHaveFocus();
  });

  it("text saved while the question stands is not lost, so the move is made", async () => {
    const post = deferred<NoteReply>();
    const { user } = await openVisit({ [`POST ${NOTES}`]: () => post.promise });
    await addNote(user, TYPED);
    await user.click(screen.getByRole("link", { name: "Klienci" }));
    expect(prompt()).toBeInTheDocument();

    act(() => {
      post.resolve({ status: 201, body: listed });
    });
    await settle();

    expect(prompt()).toBeNull();
    expect(window.location.pathname).toBe("/klienci");
  });
});

describe("Back and Forward", () => {
  // The history: the visit, then the other visit; the user is back on the first one, typing.
  async function withForward() {
    const opened = await openVisit();
    act(() => {
      navigateTo(OTHER_PATH);
    });
    await screen.findByText("Nie ma jeszcze notatek");
    await historyStep("back");
    await screen.findByText(listed.text);
    await opened.type();
    return opened;
  }

  it("a refused Forward leaves the history as it was: Forward still leads to the other visit", async () => {
    const { user } = await withForward();
    const entries = window.history.length;

    await historyStep("forward");
    await settle();
    expect(prompt()).toBeInTheDocument();
    expect(window.location.pathname).toBe(VISIT_PATH);
    await user.click(button("Zostań"));
    expect(field()).toHaveValue(TYPED);
    expect(window.history.length).toBe(entries);

    await user.clear(field());
    await historyStep("forward");
    expect(window.location.pathname).toBe(OTHER_PATH);
    expect(prompt()).toBeNull();
  });

  it("a confirmed Forward goes there, and Back from it returns to the visit", async () => {
    const { user } = await withForward();
    await historyStep("forward");
    await settle();
    await user.click(button("Odrzuć tekst i wyjdź"));
    await settle();
    expect(window.location.pathname).toBe(OTHER_PATH);

    await historyStep("back");
    expect(window.location.pathname).toBe(VISIT_PATH);
  });

  it("a second Back while the question stands still leads to the same entry", async () => {
    const { user, type } = await openVisit();
    act(() => {
      navigateTo(OTHER_PATH);
    });
    await screen.findByText("Nie ma jeszcze notatek");
    await type();

    await historyStep("back");
    await historyStep("back");
    expect(window.location.pathname).toBe(OTHER_PATH);
    await user.click(button("Odrzuć tekst i wyjdź"));
    await settle();

    expect(window.location.pathname).toBe(VISIT_PATH);
    expect(await screen.findByText(listed.text)).toBeVisible();
  });
});

describe("a logout", () => {
  const loggedOut = { status: 200 as const, raw: JSON.stringify({ status: "logged_out" }) };

  it("asks before the session ends; staying sends no logout and keeps the text", async () => {
    const { user, type, calls } = await openVisit({ [LOGOUT]: loggedOut });
    await type();

    await user.click(button("Wyloguj się"));
    expect(prompt()).toBeInTheDocument();
    await user.click(button("Zostań"));

    expect(calls.some((call) => call.method === "POST")).toBe(false);
    expect(field()).toHaveValue(TYPED);
    expect(button("Wyloguj się")).toBeEnabled();
  });

  it("confirmed, it logs out and the full load carries no warning that could be cancelled", async () => {
    const { user, type } = await openVisit({ [LOGOUT]: loggedOut });
    await type();
    expect(reloadWarns()).toBe(true);
    let warned: boolean | null = null;
    assign.mockImplementation(() => {
      warned = reloadWarns();
    });

    await user.click(button("Wyloguj się"));
    await user.click(button("Odrzuć tekst i wyjdź"));
    await settle();

    expect(assign.mock.calls).toEqual([["/"]]);
    expect(warned).toBe(false);
  });
});

describe("the guard itself", () => {
  it("a waiver lets exactly one leave through", () => {
    renderHook(() => {
      useUnsavedText(true);
    });
    waiveNextLeave();
    expect(mustAsk()).toBe(false);
    expect(mustAsk()).toBe(true);
  });

  it("starting a calendar link asks before anything is sent", async () => {
    const { calls } = stubNoteApi({});
    const { result } = renderHook(() => {
      useUnsavedText(true);
      return { link: useLinkStart(), waiting: useWaitingLeave() };
    });
    act(() => {
      result.current.link.start();
    });
    await settle();

    expect(result.current.waiting.asked).toBe(true);
    expect(result.current.link.state.kind).toBe("idle");
    expect(calls).toEqual([]);
  });
});
