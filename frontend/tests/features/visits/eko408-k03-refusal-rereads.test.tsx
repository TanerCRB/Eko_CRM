import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  deferred,
  FARM,
  listed,
  ORCHARD,
  periodUrl,
  stubVisitApi,
  visit,
  VISITS_URL,
  type RecordedCall,
  type ReplySource,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-08 K-03: a change refused because the visit differs from the screen (409 visit held,
// visit cancelled, restore it first; 404) reads the visit lists again, so the visit shows its
// current state and actions, with the refusal text still shown once the re-read answer is
// rendered, in My day and in both Visits layouts. Device in New York, synthetic values only.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const SCHEDULE = "/wizyty";
const TODAY = "2026-10-24";
const STRIP = periodUrl(TODAY, "2026-10-28");
const DAY = periodUrl(TODAY, TODAY);
const WEEK = periodUrl("2026-10-19", "2026-10-25");
const ACTION_NAMES = /^(Zmień termin|Usuń wizytę|Wizyta nie odbyła się)/;
const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";
const CANCELLED_TEXT = "Ta wizyta została odwołana i nie można jej już zmienić.";
const RESTORE_TEXT = "Klient tej wizyty jest zarchiwizowany. Przywróć go, aby zmienić termin wizyty.";
const NOT_FOUND_TEXT = "Nie znaleziono tej wizyty wśród Twoich wizyt.";
const SAVE_FAILED = "Nie udało się zapisać zmiany. Spróbuj ponownie.";
const LOAD_FAILED = "Nie udało się wczytać wizyt.";

const PLANNED = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const AS_HELD: Visit = { ...PLANNED, state: "held" };
const AS_CANCELLED: Visit = { ...PLANNED, state: "cancelled" };
const OTHER = visit("2026-10-24T15:00:00Z", "2026-10-24T16:00:00Z", "planned", ORCHARD);
const MOVE_URL = `PUT ${VISITS_URL}/${PLANNED.id}`;
const CANCEL_URL = `POST ${VISITS_URL}/${PLANNED.id}/cancel`;
const RESCHEDULE_URL = `POST ${VISITS_URL}/${PLANNED.id}/reschedule`;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

// The list routes answer `before` until the change has been answered; after it, every read waits
// for the test to release `reread`.
function refusedFlow(
  listUrls: readonly string[],
  before: readonly Visit[],
  changeRoute: string,
  refusal: VisitReply,
) {
  let answered = false;
  const reread = deferred<VisitReply>();
  const routes: Record<string, ReplySource> = {
    [changeRoute]: () => {
      answered = true;
      return Promise.resolve(refusal);
    },
  };
  for (const url of listUrls) {
    routes[`GET ${url}`] = () => (answered ? reread.promise : Promise.resolve(listed(...before)));
  }
  return { routes, reread };
}

async function openScreen(path: string, routes: Record<string, ReplySource>) {
  clockAt("2026-10-24T12:00:00Z");
  const stub = stubVisitApi(routes);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  await screen.findByText(FARM.name);
  return { ...stub, user };
}

async function release(reread: ReturnType<typeof deferred<VisitReply>>, reply: VisitReply) {
  reread.resolve(reply);
  await act(async () => {
    await reread.promise;
  });
}

function changes(calls: readonly RecordedCall[]) {
  return calls.filter((call) => call.method !== "GET");
}

// The list reads sent after the change request, by URL.
function readsAfterChange(calls: readonly RecordedCall[]): string[] {
  const at = calls.findIndex((call) => call.method !== "GET");
  return calls.slice(at + 1).filter((call) => call.method === "GET").map((call) => call.url);
}

function actionNames(scope: HTMLElement): string[] {
  return within(scope)
    .queryAllByRole("button", { name: ACTION_NAMES })
    .map((button) => button.textContent);
}

// The list item holding the customer's heading, wherever the screen lists it.
function itemOf(name: string): HTMLElement {
  const found = screen
    .getAllByRole("listitem")
    .find((item) => within(item).queryByRole("heading", { name }) !== null);
  if (found === undefined) {
    throw new Error(`no listed visit for ${name}`);
  }
  return found;
}

function nextCard(): HTMLElement {
  return screen.getByRole("article", { name: "Najbliższa wizyta" });
}

async function moveAndSave(user: ReturnType<typeof userEvent.setup>, scope: HTMLElement) {
  await user.click(within(scope).getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
}

describe("K-03: a 409 visit held on a move reads the lists again in every screen", () => {
  it("My day: both reads are taken again, the visit turns Held in the agenda, the text stays", async () => {
    const { routes, reread } = refusedFlow([STRIP, DAY], [PLANNED], MOVE_URL, {
      status: 409,
      body: { detail: "visit held" },
    });
    const { calls, user } = await openScreen(MY_DAY, routes);

    await moveAndSave(user, nextCard());
    await screen.findAllByText(HELD_TEXT);
    await release(reread, listed(AS_HELD));

    const row = itemOf(FARM.name);
    expect(within(row).getByText("Odbyta")).toBeVisible();
    expect(actionNames(row)).toEqual(["Wizyta nie odbyła się"]);
    expect(screen.queryByRole("article", { name: "Najbliższa wizyta" })).not.toBeInTheDocument();
    expect(readsAfterChange(calls)).toEqual(expect.arrayContaining([DAY, STRIP]));
    expect(screen.getByText(HELD_TEXT)).toBeVisible();
    expect(changes(calls)).toHaveLength(1);
  });

  it("Visits, week layout: the week is read again and the visit turns Held, the text stays", async () => {
    const { routes, reread } = refusedFlow([WEEK], [PLANNED], MOVE_URL, {
      status: 409,
      body: { detail: "visit held" },
    });
    const { calls, user } = await openScreen(SCHEDULE, routes);

    await moveAndSave(user, itemOf(FARM.name));
    await screen.findAllByText(HELD_TEXT);
    await release(reread, listed(AS_HELD));

    const row = itemOf(FARM.name);
    expect(within(row).getByText("Odbyta")).toBeVisible();
    expect(actionNames(row)).toEqual(["Wizyta nie odbyła się"]);
    expect(readsAfterChange(calls)).toEqual([WEEK]);
    expect(screen.getByText(HELD_TEXT)).toBeVisible();
    expect(changes(calls)).toHaveLength(1);
  });

  it("Visits, all layout: every visit is read again and the visit turns Held, the text stays", async () => {
    const { routes, reread } = refusedFlow([WEEK, VISITS_URL], [PLANNED], MOVE_URL, {
      status: 409,
      body: { detail: "visit held" },
    });
    const { calls, user } = await openScreen(SCHEDULE, routes);
    await user.click(screen.getByRole("button", { name: "Wszystkie wizyty" }));
    await screen.findByRole("region", { name: "Wszystkie wizyty" });
    await within(screen.getByRole("region", { name: "Wszystkie wizyty" })).findByText(FARM.name);

    await moveAndSave(user, itemOf(FARM.name));
    await screen.findAllByText(HELD_TEXT);
    await release(reread, listed(AS_HELD));

    const row = itemOf(FARM.name);
    expect(within(row).getByText("Odbyta")).toBeVisible();
    expect(actionNames(row)).toEqual(["Wizyta nie odbyła się"]);
    expect(readsAfterChange(calls)).toEqual([VISITS_URL]);
    expect(screen.getByText(HELD_TEXT)).toBeVisible();
    expect(changes(calls)).toHaveLength(1);
  });
});

describe("K-03 edges", () => {
  it("409 visit cancelled on cancel: the visit is re-read as Cancelled and offers nothing", async () => {
    const { routes, reread } = refusedFlow([STRIP, DAY], [PLANNED], CANCEL_URL, {
      status: 409,
      body: { detail: "visit cancelled" },
    });
    const { calls, user } = await openScreen(MY_DAY, routes);
    await user.click(within(nextCard()).getByRole("button", { name: /^Usuń wizytę/ }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Odwołaj wizytę" }));
    await screen.findAllByText(CANCELLED_TEXT);
    await release(reread, listed(AS_CANCELLED));

    const row = itemOf(FARM.name);
    expect(within(row).getByText("Odwołana")).toBeVisible();
    expect(within(row).queryAllByRole("button")).toEqual([]);
    expect(screen.getByText(CANCELLED_TEXT)).toBeVisible();
    expect(readsAfterChange(calls)).toEqual(expect.arrayContaining([DAY, STRIP]));
    expect(changes(calls)).toHaveLength(1);
  });

  it("409 restore it first: nothing visible changes, so the proof is the reads taken again", async () => {
    const { routes, reread } = refusedFlow([STRIP, DAY], [PLANNED], MOVE_URL, {
      status: 409,
      body: { detail: "restore it first" },
    });
    const { calls, user } = await openScreen(MY_DAY, routes);

    await moveAndSave(user, nextCard());
    await screen.findAllByText(RESTORE_TEXT);
    await release(reread, listed(PLANNED));

    expect(readsAfterChange(calls)).toEqual(expect.arrayContaining([DAY, STRIP]));
    expect(readsAfterChange(calls)).toHaveLength(2);
    expect(screen.getByText(RESTORE_TEXT)).toBeVisible();
    expect(changes(calls)).toHaveLength(1);
  });

  it("reschedule from the delete prompt, answered 409 visit held, reads the lists again", async () => {
    const { routes, reread } = refusedFlow([STRIP, DAY], [PLANNED], RESCHEDULE_URL, {
      status: 409,
      body: { detail: "visit held" },
    });
    const { calls, user } = await openScreen(MY_DAY, routes);
    await user.click(within(nextCard()).getByRole("button", { name: /^Usuń wizytę/ }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "Przełóż na inny termin" }),
    );
    const form = screen.getByRole("dialog", { name: "Przełóż wizytę" });
    await user.click(within(form).getByRole("button", { name: "Przełóż wizytę" }));
    await screen.findAllByText(HELD_TEXT);
    await release(reread, listed(AS_HELD));

    const row = itemOf(FARM.name);
    expect(within(row).getByText("Odbyta")).toBeVisible();
    expect(actionNames(row)).toEqual(["Wizyta nie odbyła się"]);
    expect(screen.getByText(HELD_TEXT)).toBeVisible();
    expect(readsAfterChange(calls)).toEqual(expect.arrayContaining([DAY, STRIP]));
    expect(changes(calls)).toHaveLength(1);
  });

  it("404 on a move: the re-read no longer holds the visit, so it leaves the list; the text stays", async () => {
    const { routes, reread } = refusedFlow([STRIP, DAY], [PLANNED, OTHER], MOVE_URL, {
      status: 404,
      body: { detail: "not found" },
    });
    const { calls, user } = await openScreen(MY_DAY, routes);

    await moveAndSave(user, nextCard());
    await screen.findAllByText(NOT_FOUND_TEXT);
    await release(reread, listed(OTHER));

    expect(within(nextCard()).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
    expect(screen.queryByText(FARM.name)).not.toBeInTheDocument();
    expect(screen.getByText(NOT_FOUND_TEXT)).toBeVisible();
    expect(readsAfterChange(calls)).toEqual(expect.arrayContaining([DAY, STRIP]));
    expect(changes(calls)).toHaveLength(1);
  });

  it("404 on a cancel in the week layout: the visit leaves the week; the text stays", async () => {
    const { routes, reread } = refusedFlow([WEEK], [PLANNED, OTHER], CANCEL_URL, {
      status: 404,
      body: { detail: "not found" },
    });
    const { calls, user } = await openScreen(SCHEDULE, routes);
    await user.click(within(itemOf(FARM.name)).getByRole("button", { name: /^Usuń wizytę/ }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Odwołaj wizytę" }));
    await screen.findAllByText(NOT_FOUND_TEXT);
    await release(reread, listed(OTHER));

    expect(screen.getByText(ORCHARD.name)).toBeVisible();
    expect(screen.queryByText(FARM.name)).not.toBeInTheDocument();
    expect(screen.getByText(NOT_FOUND_TEXT)).toBeVisible();
    expect(readsAfterChange(calls)).toEqual([WEEK]);
    expect(changes(calls)).toHaveLength(1);
  });

  it("the re-read fails: the list says so, and the refusal text is kept, not a false success", async () => {
    const { routes, reread } = refusedFlow([STRIP, DAY], [PLANNED], MOVE_URL, {
      status: 409,
      body: { detail: "visit held" },
    });
    const { calls, user } = await openScreen(MY_DAY, routes);

    await moveAndSave(user, nextCard());
    await screen.findAllByText(HELD_TEXT);
    await release(reread, { status: 500, body: { detail: "storage unavailable" } });

    expect(screen.getByText(LOAD_FAILED)).toBeVisible();
    expect(screen.getByText(HELD_TEXT)).toBeVisible();
    expect(screen.queryByText(SAVE_FAILED)).not.toBeInTheDocument();
    expect(changes(calls)).toHaveLength(1);
  });
});
