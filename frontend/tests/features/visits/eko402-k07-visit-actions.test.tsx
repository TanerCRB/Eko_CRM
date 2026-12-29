import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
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

// EKO-4-02 K-07: the visit actions on My day. A Planned visit offers the move dialog and the delete
// prompt, a Held one only "did not happen", a Cancelled one nothing; the actions are offered by
// role only (Q-5 A); the move sends the typed wall time and shows the DST reasons at their fields;
// the delete prompt asks reschedule-or-cancel before sending anything; each submit sends one
// request; a not-own 403 has its own message. Device in New York, synthetic values only.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const TODAY = "2026-10-24";
const NONEXISTENT =
  "Tej godziny nie ma tego dnia: zegary przestawia się wtedy o godzinę do przodu. Wybierz inną godzinę.";
const AMBIGUOUS =
  "Ta godzina występuje tego dnia dwa razy: zegary cofa się wtedy o godzinę. Wybierz inną godzinę.";
const NOT_OWN = "Ta wizyta należy do innego handlowca. Zmienić ją może tylko jej opiekun.";
const ACCOUNT_REFUSED = "Twoje konto nie może zmieniać wizyt.";
const ACTION_NAMES = /^(Zmień termin|Usuń wizytę|Wizyta nie odbyła się)/;

const PASIEKA = { ...ORCHARD, id: "6f2a3d4c-5e6f-4a7b-8c9d-0e1f2a3b4c5d", name: "Pasieka Na Wzgórzu" };
const HELD = visit("2026-10-24T08:00:00Z", "2026-10-24T09:00:00Z", "held", ORCHARD);
const PLANNED = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const CANCELLED = visit("2026-10-24T15:00:00Z", "2026-10-24T16:00:00Z", "cancelled", PASIEKA, null, true);
const MOVED = visit(
  "2026-10-24T16:30:00Z",
  "2026-10-24T17:00:00Z",
  "planned",
  { ...FARM, id: "7a8b9c0d-1e2f-4a3b-8c4d-5e6f7a8b9c0d", name: "Ferma Za Rzeką" },
  null,
  true,
);

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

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

function day(...items: Visit[]): Record<string, ReplySource> {
  return {
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: listed(...items),
    [`GET ${periodUrl(TODAY, TODAY)}`]: listed(...items),
    // A rep who also manages asks for its own visits only (EKO-4-14, #276).
    [`GET ${periodUrl(TODAY, "2026-10-28")}&own=true`]: listed(...items),
    [`GET ${periodUrl(TODAY, TODAY)}&own=true`]: listed(...items),
  };
}

async function openMyDay(
  routes: Record<string, ReplySource>,
  roles: SessionInfo["roles"] = ["rep"],
) {
  clockAt("2026-10-24T12:00:00Z");
  const stub = stubVisitApi(routes);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", MY_DAY);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
  await screen.findByRole("article", { name: "Najbliższa wizyta" });
  return { ...stub, user };
}

function nextCard() {
  return screen.getByRole("article", { name: "Najbliższa wizyta" });
}

function row(name: string): HTMLElement {
  const agenda = screen.getByRole("list", { name: "Agenda dnia" });
  const found = within(agenda)
    .getAllByRole("listitem")
    .find((item) => within(item).queryByRole("heading", { name }) !== null);
  if (found === undefined) {
    throw new Error(`no agenda row for ${name}`);
  }
  return found;
}

function actionNames(scope: HTMLElement): string[] {
  return within(scope)
    .queryAllByRole("button", { name: ACTION_NAMES })
    .map((button) => button.textContent);
}

function changes(calls: readonly RecordedCall[]) {
  return calls.filter((call) => call.method !== "GET");
}

describe("K-07: what each visit offers, and the Cancelled and Moved marks", () => {
  it("Planned offers move and delete, Held only did-not-happen, Cancelled is marked and offers nothing", async () => {
    await openMyDay(day(HELD, PLANNED, CANCELLED, MOVED));

    expect(actionNames(nextCard())).toEqual(["Zmień termin", "Usuń wizytę"]);
    expect(actionNames(row(ORCHARD.name))).toEqual(["Wizyta nie odbyła się"]);
    expect(actionNames(row(MOVED.customer.name))).toEqual(["Zmień termin", "Usuń wizytę"]);

    const cancelled = row(PASIEKA.name);
    expect(within(cancelled).getByText("Odwołana")).toBeVisible();
    expect(within(cancelled).queryByText("Zaplanowana")).not.toBeInTheDocument();
    expect(within(cancelled).queryAllByRole("button")).toEqual([]);
  });

  it("a moved visit shows the Moved mark; contrast: a visit never moved shows none", async () => {
    await openMyDay(day(PLANNED, MOVED));

    expect(within(row(MOVED.customer.name)).getByText("Przełożona")).toBeVisible();
    expect(within(row(MOVED.customer.name)).getByText("Zaplanowana")).toBeVisible();
    expect(within(nextCard()).queryByText("Przełożona")).not.toBeInTheDocument();
  });

  it("a manager-only caller is offered no action; a rep+manager caller is offered them", async () => {
    await openMyDay(day(HELD, PLANNED, MOVED), ["manager"]);
    expect(screen.queryAllByRole("button", { name: ACTION_NAMES })).toEqual([]);
  });

  it("contrast: a rep+manager caller is offered the same actions as a rep", async () => {
    await openMyDay(day(HELD, PLANNED, MOVED), ["rep", "manager"]);
    expect(actionNames(nextCard())).toEqual(["Zmień termin", "Usuń wizytę"]);
    expect(actionNames(row(ORCHARD.name))).toEqual(["Wizyta nie odbyła się"]);
  });
});

describe("K-07: the move dialog sends the typed wall time and shows the DST reasons at their fields", () => {
  async function openMove(routes: Record<string, ReplySource>, roles?: SessionInfo["roles"]) {
    const opened = await openMyDay({ ...day(PLANNED), ...routes }, roles);
    await opened.user.click(within(nextCard()).getByRole("button", { name: /^Zmień termin/ }));
    const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
    return { ...opened, dialog };
  }

  async function retype(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, value: string) {
    await user.clear(field);
    await user.type(field, value);
  }

  it("starts from the stored Warsaw times and own address and PUTs exactly what was typed", async () => {
    const moved: Visit = { ...PLANNED, starts_at: "2026-10-25T00:30:00Z", ends_at: "2026-10-25T02:30:00Z", moved: true };
    const { calls, user, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: { status: 200, body: moved },
    });

    expect(within(dialog).getByText(FARM.name)).toBeVisible();
    expect(within(dialog).getByLabelText(/^Data rozpoczęcia/)).toHaveValue(TODAY);
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("15:00");
    expect(within(dialog).getByLabelText(/^Data zakończenia/)).toHaveValue(TODAY);
    expect(within(dialog).getByLabelText(/^Godzina zakończenia/)).toHaveValue("16:00");
    expect(within(dialog).getByLabelText(/^Adres spotkania/)).toHaveValue("Łąkowa 3");

    await retype(user, within(dialog).getByLabelText(/^Data rozpoczęcia/), "2026-10-25");
    await retype(user, within(dialog).getByLabelText(/^Godzina rozpoczęcia/), "02:30");
    await retype(user, within(dialog).getByLabelText(/^Data zakończenia/), "2026-10-25");
    await retype(user, within(dialog).getByLabelText(/^Godzina zakończenia/), "03:30");
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));

    expect(changes(calls)).toEqual([
      {
        method: "PUT",
        url: `${VISITS_URL}/${PLANNED.id}`,
        body: {
          start: { date: "2026-10-25", time: "02:30" },
          end: { date: "2026-10-25", time: "03:30" },
          own_address: "Łąkowa 3",
        },
      },
    ]);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("a cleared own address is left out of the body, which the server reads as none", async () => {
    const { calls, user, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: { status: 200, body: { ...PLANNED, own_address: null } },
    });
    await user.clear(within(dialog).getByLabelText(/^Adres spotkania/));
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));

    expect(changes(calls).map((call) => call.body)).toStrictEqual([
      { start: { date: TODAY, time: "15:00" }, end: { date: TODAY, time: "16:00" } },
    ]);
  });

  it("nonexistent and ambiguous are shown at the start and end times, with the typed values kept", async () => {
    const { user, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: {
        status: 422,
        body: {
          detail: [
            { type: "nonexistent_local_time", loc: ["body", "start"], msg: "fixed text" },
            { type: "ambiguous_local_time", loc: ["body", "end"], msg: "fixed text" },
          ],
        },
      },
    });
    await retype(user, within(dialog).getByLabelText(/^Data rozpoczęcia/), "2026-03-29");
    await retype(user, within(dialog).getByLabelText(/^Godzina rozpoczęcia/), "02:30");
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));

    const startTime = within(dialog).getByLabelText(/^Godzina rozpoczęcia/);
    const endTime = within(dialog).getByLabelText(/^Godzina zakończenia/);
    expect(await within(dialog).findByText(NONEXISTENT)).toBeVisible();
    expect(startTime).toHaveAccessibleDescription(NONEXISTENT);
    expect(endTime).toHaveAccessibleDescription(AMBIGUOUS);
    expect(within(dialog).getByLabelText(/^Data rozpoczęcia/)).toHaveValue("2026-03-29");
    expect(startTime).toHaveValue("02:30");
    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBeVisible();
  });

  it("a successful move re-reads My day, so the visit shows on its new Warsaw day", async () => {
    // 00:30 Warsaw on 25 October is still 24 October in New York.
    const moved: Visit = { ...PLANNED, starts_at: "2026-10-24T22:30:00Z", ends_at: "2026-10-24T23:30:00Z", moved: true };
    let after = false;
    const listing = (before: Visit[], later: Visit[]) => () =>
      Promise.resolve(listed(...(after ? later : before)));
    const { user, dialog } = await openMove({
      [`GET ${periodUrl(TODAY, "2026-10-28")}`]: listing([PLANNED], [moved]),
      [`GET ${periodUrl(TODAY, TODAY)}`]: listing([PLANNED], []),
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: () => {
        after = true;
        return Promise.resolve<VisitReply>({ status: 200, body: moved });
      },
    });
    expect(screen.getByRole("button", { name: "sobota, 24 października 2026" })).toHaveTextContent("1 wizyta");

    await retype(user, within(dialog).getByLabelText(/^Data rozpoczęcia/), "2026-10-25");
    await retype(user, within(dialog).getByLabelText(/^Godzina rozpoczęcia/), "00:30");
    await retype(user, within(dialog).getByLabelText(/^Data zakończenia/), "2026-10-25");
    await retype(user, within(dialog).getByLabelText(/^Godzina zakończenia/), "01:30");
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));

    expect(await screen.findByRole("heading", { name: "Czas na rozmowę" })).toBeVisible();
    expect(screen.getByRole("button", { name: "niedziela, 25 października 2026" })).toHaveTextContent("1 wizyta");
    expect(screen.getByRole("button", { name: "sobota, 24 października 2026" })).toHaveTextContent("0 wizyt");
  });

  it("a double click on save sends one PUT", async () => {
    const pending = deferred<VisitReply>();
    const { calls, user, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: () => pending.promise,
    });
    await user.dblClick(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    pending.resolve({ status: 200, body: PLANNED });
    await act(async () => {
      await pending.promise;
    });
    expect(changes(calls)).toHaveLength(1);
  });

  it("two submits in one tick, before the button is disabled, send one PUT", async () => {
    const pending = deferred<VisitReply>();
    const { calls, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: () => pending.promise,
    });
    const form = within(dialog).getByRole("button", { name: "Zapisz zmiany" }).closest("form");
    if (form === null) {
      throw new Error("the move dialog holds no form");
    }
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    pending.resolve({ status: 200, body: PLANNED });
    await act(async () => {
      await pending.promise;
    });
    expect(changes(calls)).toHaveLength(1);
  });

  it("a 409 visit held says the visit has already taken place", async () => {
    const { user, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: { status: 409, body: { detail: "visit held" } },
    });
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    expect(
      await within(dialog).findByText("Ta wizyta już się odbyła, więc nie można zmienić jej terminu."),
    ).toBeVisible();
  });

  it("rep+manager: the 403 not permitted shows the not-own message, not the account message", async () => {
    const { user, dialog } = await openMove(
      { [`PUT ${VISITS_URL}/${PLANNED.id}`]: { status: 403, body: { detail: "not permitted" } } },
      ["rep", "manager"],
    );
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    expect(await within(dialog).findByText(NOT_OWN)).toBeVisible();
    expect(within(dialog).queryByText(ACCOUNT_REFUSED)).not.toBeInTheDocument();
  });

  it("contrast: a rep-only caller's 403 shows the account message", async () => {
    const { user, dialog } = await openMove({
      [`PUT ${VISITS_URL}/${PLANNED.id}`]: { status: 403, body: { detail: "not permitted" } },
    });
    await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
    expect(await within(dialog).findByText(ACCOUNT_REFUSED)).toBeVisible();
    expect(within(dialog).queryByText(NOT_OWN)).not.toBeInTheDocument();
  });

  it("closing the dialog sends nothing", async () => {
    const { calls, user, dialog } = await openMove({});
    await user.click(within(dialog).getByRole("button", { name: "Zamknij" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(changes(calls)).toEqual([]);
  });

  it("markup in the customer name and own address renders as text in the dialog", async () => {
    const marked: Visit = {
      ...PLANNED,
      customer: { ...FARM, name: "<b>Ferma</b> & Syn" },
      own_address: "<img src=x onerror=alert(1)> Łąkowa 3",
    };
    const opened = await openMyDay(day(marked));
    await opened.user.click(within(nextCard()).getByRole("button", { name: /^Zmień termin/ }));
    const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
    expect(within(dialog).getByText("<b>Ferma</b> & Syn")).toBeVisible();
    expect(within(dialog).getByLabelText(/^Adres spotkania/)).toHaveValue(
      "<img src=x onerror=alert(1)> Łąkowa 3",
    );
    expect(document.querySelector("img[src='x']")).toBeNull();
    expect(document.querySelector("dialog b")).toBeNull();
  });
});

describe("K-07: delete asks reschedule-or-cancel at once and sends nothing before a choice", () => {
  const CANCEL_URL = `${VISITS_URL}/${PLANNED.id}/cancel`;
  const RESCHEDULE_URL = `${VISITS_URL}/${PLANNED.id}/reschedule`;

  async function openDelete(routes: Record<string, ReplySource>, roles?: SessionInfo["roles"]) {
    const opened = await openMyDay({ ...day(PLANNED), ...routes }, roles);
    await opened.user.click(within(nextCard()).getByRole("button", { name: /^Usuń wizytę/ }));
    const dialog = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
    return { ...opened, dialog };
  }

  it("the prompt offers both choices at once and has sent nothing; closing it sends nothing", async () => {
    const { calls, user, dialog } = await openDelete({});

    expect(within(dialog).getByRole("button", { name: "Przełóż na inny termin" })).toBeVisible();
    expect(within(dialog).getByRole("button", { name: "Odwołaj wizytę" })).toBeVisible();
    expect(changes(calls)).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: "Zamknij" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(changes(calls)).toEqual([]);
  });

  it("cancel sends one POST to /cancel with no body, and the visit is re-read as Cancelled", async () => {
    let after = false;
    const cancelled: Visit = { ...PLANNED, state: "cancelled" };
    const listing = () => Promise.resolve(listed(after ? cancelled : PLANNED));
    const { calls, user, dialog } = await openDelete({
      [`GET ${periodUrl(TODAY, "2026-10-28")}`]: listing,
      [`GET ${periodUrl(TODAY, TODAY)}`]: listing,
      [`POST ${CANCEL_URL}`]: () => {
        after = true;
        return Promise.resolve<VisitReply>({ status: 200, body: cancelled });
      },
    });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));

    expect(changes(calls)).toEqual([{ method: "POST", url: CANCEL_URL, body: undefined }]);
    const agenda = await screen.findByRole("list", { name: "Agenda dnia" });
    expect(within(agenda).getByText("Odwołana")).toBeVisible();
    expect(screen.queryByRole("article", { name: "Najbliższa wizyta" })).not.toBeInTheDocument();
  });

  it("reschedule opens the times form and sends one POST to /reschedule with the typed times", async () => {
    const { calls, user, dialog } = await openDelete({
      [`POST ${RESCHEDULE_URL}`]: { status: 200, body: { ...PLANNED, moved: true } },
    });
    await user.click(within(dialog).getByRole("button", { name: "Przełóż na inny termin" }));
    expect(changes(calls)).toEqual([]);

    const form = screen.getByRole("dialog", { name: "Przełóż wizytę" });
    expect(within(form).queryByLabelText(/^Adres spotkania/)).not.toBeInTheDocument();
    const startDate = within(form).getByLabelText(/^Data rozpoczęcia/);
    await user.clear(startDate);
    await user.type(startDate, "2026-10-26");
    const endDate = within(form).getByLabelText(/^Data zakończenia/);
    await user.clear(endDate);
    await user.type(endDate, "2026-10-26");
    await user.click(within(form).getByRole("button", { name: "Przełóż wizytę" }));

    expect(changes(calls)).toEqual([
      {
        method: "POST",
        url: RESCHEDULE_URL,
        body: {
          start: { date: "2026-10-26", time: "15:00" },
          end: { date: "2026-10-26", time: "16:00" },
        },
      },
    ]);
  });

  it("the reschedule form shows the DST reasons at their fields with the values kept", async () => {
    const { user, dialog } = await openDelete({
      [`POST ${RESCHEDULE_URL}`]: {
        status: 422,
        body: { detail: [{ type: "ambiguous_local_time", loc: ["body", "start"], msg: "x" }] },
      },
    });
    await user.click(within(dialog).getByRole("button", { name: "Przełóż na inny termin" }));
    const form = screen.getByRole("dialog", { name: "Przełóż wizytę" });
    const startTime = within(form).getByLabelText(/^Godzina rozpoczęcia/);
    await user.clear(startTime);
    await user.type(startTime, "02:30");
    await user.click(within(form).getByRole("button", { name: "Przełóż wizytę" }));

    expect(await within(form).findByText(AMBIGUOUS)).toBeVisible();
    expect(startTime).toHaveAccessibleDescription(AMBIGUOUS);
    expect(startTime).toHaveValue("02:30");
  });

  it("a double click on cancel sends one POST", async () => {
    const pending = deferred<VisitReply>();
    const { calls, user, dialog } = await openDelete({ [`POST ${CANCEL_URL}`]: () => pending.promise });
    await user.dblClick(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
    pending.resolve({ status: 200, body: { ...PLANNED, state: "cancelled" } });
    await act(async () => {
      await pending.promise;
    });
    expect(changes(calls)).toHaveLength(1);
  });

  it("two clicks on cancel in one tick send one POST", async () => {
    const pending = deferred<VisitReply>();
    const { calls, dialog } = await openDelete({ [`POST ${CANCEL_URL}`]: () => pending.promise });
    const cancel = within(dialog).getByRole("button", { name: "Odwołaj wizytę" });
    act(() => {
      fireEvent.click(cancel);
      fireEvent.click(cancel);
    });
    pending.resolve({ status: 200, body: { ...PLANNED, state: "cancelled" } });
    await act(async () => {
      await pending.promise;
    });
    expect(changes(calls)).toHaveLength(1);
  });

  it("two reschedule submits in one tick send one POST", async () => {
    const pending = deferred<VisitReply>();
    const { calls, user, dialog } = await openDelete({
      [`POST ${RESCHEDULE_URL}`]: () => pending.promise,
    });
    await user.click(within(dialog).getByRole("button", { name: "Przełóż na inny termin" }));
    const form = screen.getByRole("dialog", { name: "Przełóż wizytę" }).querySelector("form");
    if (form === null) {
      throw new Error("the reschedule dialog holds no form");
    }
    act(() => {
      fireEvent.submit(form);
      fireEvent.submit(form);
    });
    pending.resolve({ status: 200, body: { ...PLANNED, moved: true } });
    await act(async () => {
      await pending.promise;
    });
    expect(changes(calls)).toHaveLength(1);
  });

  it("rep+manager: a 403 on cancel shows the not-own message", async () => {
    const { user, dialog } = await openDelete(
      { [`POST ${CANCEL_URL}`]: { status: 403, body: { detail: "not permitted" } } },
      ["rep", "manager"],
    );
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
    expect(await within(dialog).findByText(NOT_OWN)).toBeVisible();
    expect(within(dialog).queryByText(ACCOUNT_REFUSED)).not.toBeInTheDocument();
  });
});

describe('K-07: a Held visit is marked "did not happen" through the cancel', () => {
  const CANCEL_URL = `${VISITS_URL}/${HELD.id}/cancel`;

  async function openDidNotHappen(routes: Record<string, ReplySource>) {
    const opened = await openMyDay({ ...day(HELD, PLANNED), ...routes });
    await opened.user.click(
      within(row(ORCHARD.name)).getByRole("button", { name: /^Wizyta nie odbyła się/ }),
    );
    const dialog = screen.getByRole("dialog", { name: "Wizyta nie odbyła się?" });
    return { ...opened, dialog };
  }

  it("opening the question sends nothing; confirming sends one POST to /cancel", async () => {
    const { calls, user, dialog } = await openDidNotHappen({
      [`POST ${CANCEL_URL}`]: { status: 200, body: { ...HELD, state: "cancelled" } },
    });
    expect(changes(calls)).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: "Potwierdź" }));
    expect(changes(calls)).toEqual([{ method: "POST", url: CANCEL_URL, body: undefined }]);
  });

  it("two confirms in one tick send one POST", async () => {
    const pending = deferred<VisitReply>();
    const { calls, dialog } = await openDidNotHappen({ [`POST ${CANCEL_URL}`]: () => pending.promise });
    const confirm = within(dialog).getByRole("button", { name: "Potwierdź" });
    act(() => {
      fireEvent.click(confirm);
      fireEvent.click(confirm);
    });
    pending.resolve({ status: 200, body: { ...HELD, state: "cancelled" } });
    await act(async () => {
      await pending.promise;
    });
    expect(changes(calls)).toHaveLength(1);
  });
});
