import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  FARM,
  listed,
  ORCHARD,
  periodUrl,
  stubVisitApi,
  visit,
  VISITS_URL,
  type NamedVisitCustomer,
  type ReplySource,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-08 fix round 1 (Reviewer R-01, R-02, R-03) in My day, device in New York, synthetic values.
// R-01 (G-2a): a refused dialog whose action is still offered stays open, with the typed values and
// the refusal text, when the re-read moves its visit between the next-visit card and the agenda.
// R-02: a dialog closed by the re-read hands focus to the refusal text, not to <body>.
// R-03: the refusal text outside a dialog does not outlive a later change in the same list.
inDeviceZone();

const MY_DAY = "/moj-dzien";
const TODAY = "2026-10-24";
const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";
const CANCELLED_TEXT = "Ta wizyta została odwołana i nie można jej już zmienić.";
const RESTORE_TEXT = "Klient tej wizyty jest zarchiwizowany. Przywróć go, aby zmienić termin wizyty.";
const APIARY: NamedVisitCustomer = { ...ORCHARD, id: "6f2a3d4c-5e6f-4a7b-8c9d-0e1f2a3b4c5d", name: "Pasieka Testowa" };

const FIRST = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");
const SECOND = visit("2026-10-24T15:00:00Z", "2026-10-24T16:00:00Z", "planned", ORCHARD);
// Starts before FIRST: once listed, it is the next visit and FIRST moves into the agenda.
const EARLIER = visit("2026-10-24T12:30:00Z", "2026-10-24T12:45:00Z", "planned", APIARY);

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

interface Change {
  route: string;
  reply: VisitReply;
  // What every list read answers once this change has been answered.
  after: readonly Visit[];
}

// Both My day reads answer `first` until a change is answered, then that change's `after`.
async function openMyDay(first: readonly Visit[], changes: readonly Change[]) {
  let current = first;
  const list: ReplySource = () => Promise.resolve(listed(...current));
  const routes: Record<string, ReplySource> = {
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: list,
    [`GET ${periodUrl(TODAY, TODAY)}`]: list,
  };
  for (const change of changes) {
    routes[change.route] = () => {
      current = change.after;
      return Promise.resolve(change.reply);
    };
  }
  clockAt("2026-10-24T12:00:00Z");
  stubVisitApi(routes);
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
  window.history.replaceState(null, "", MY_DAY);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  await screen.findByRole("article", { name: "Najbliższa wizyta" });
  return user;
}

function card(): HTMLElement {
  return screen.getByRole("article", { name: "Najbliższa wizyta" });
}

function agendaItemOf(name: string): HTMLElement {
  const found = within(screen.getByRole("list", { name: "Agenda dnia" }))
    .getAllByRole("listitem")
    .find((item) => within(item).queryByRole("heading", { name }) !== null);
  if (found === undefined) {
    throw new Error(`no agenda row for ${name}`);
  }
  return found;
}

const moveUrl = (refused: Visit) => `PUT ${VISITS_URL}/${refused.id}`;
const cancelUrl = (refused: Visit) => `POST ${VISITS_URL}/${refused.id}/cancel`;

async function moveWithTypedStart(user: ReturnType<typeof userEvent.setup>, from: HTMLElement) {
  await user.click(within(from).getByRole("button", { name: /^Zmień termin/ }));
  const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
  const startTime = within(dialog).getByLabelText(/^Godzina rozpoczęcia/);
  await user.clear(startTime);
  await user.type(startTime, "16:30");
  await user.click(within(dialog).getByRole("button", { name: "Zapisz zmiany" }));
  return dialog;
}

describe("R-01 (G-2a): a still-offered refused dialog survives its visit moving between the card and the agenda", () => {
  it("agenda row becomes the next-visit card: the same dialog stays with the typed values and the refusal text inside it", async () => {
    const user = await openMyDay(
      [FIRST, SECOND],
      [
        {
          route: moveUrl(SECOND),
          reply: { status: 409, body: { detail: "restore it first" } },
          after: [{ ...FIRST, state: "held" }, SECOND],
        },
      ],
    );
    const dialog = await moveWithTypedStart(user, agendaItemOf(ORCHARD.name));
    await waitFor(() => {
      expect(within(card()).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
    });

    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(dialog).toBeVisible();
    expect(within(dialog).getByText(RESTORE_TEXT)).toBeVisible();
    expect(screen.getAllByText(RESTORE_TEXT)).toHaveLength(1);
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("16:30");
  });

  it("next-visit card becomes an agenda row while still Planned: the same dialog stays with the typed values and the refusal text inside it", async () => {
    const user = await openMyDay(
      [FIRST, SECOND],
      [
        {
          route: moveUrl(FIRST),
          reply: { status: 409, body: { detail: "restore it first" } },
          after: [EARLIER, FIRST, SECOND],
        },
      ],
    );
    const dialog = await moveWithTypedStart(user, card());
    await waitFor(() => {
      expect(within(card()).getByRole("heading", { name: APIARY.name })).toBeVisible();
    });

    expect(within(agendaItemOf(FARM.name)).getByRole("button", { name: /^Zmień termin/ })).toBeVisible();
    expect(screen.getByRole("dialog", { name: "Zmień termin wizyty" })).toBe(dialog);
    expect(dialog).toBeVisible();
    expect(within(dialog).getByText(RESTORE_TEXT)).toBeVisible();
    expect(screen.getAllByText(RESTORE_TEXT)).toHaveLength(1);
    expect(within(dialog).getByLabelText(/^Godzina rozpoczęcia/)).toHaveValue("16:30");
  });

  it("the relocated dialog closed by the user takes the text with it and returns focus to the visit's action where it is now listed", async () => {
    const user = await openMyDay(
      [FIRST, SECOND],
      [
        {
          route: moveUrl(SECOND),
          reply: { status: 409, body: { detail: "restore it first" } },
          after: [{ ...FIRST, state: "held" }, SECOND],
        },
      ],
    );
    const dialog = await moveWithTypedStart(user, agendaItemOf(ORCHARD.name));
    await waitFor(() => {
      expect(within(card()).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
    });
    await user.click(within(dialog).getByRole("button", { name: "Zamknij" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByText(RESTORE_TEXT)).not.toBeInTheDocument();
    expect(within(card()).getByRole("button", { name: /^Zmień termin/ })).toHaveFocus();
  });
});

describe("R-02: a dialog closed by the re-read hands focus to the refusal text", () => {
  it("a move answered 409 visit held, re-read as Held: the refusal text outside the dialog has focus", async () => {
    const user = await openMyDay(
      [FIRST, SECOND],
      [
        {
          route: moveUrl(SECOND),
          reply: { status: 409, body: { detail: "visit held" } },
          after: [FIRST, { ...SECOND, state: "held" }],
        },
      ],
    );
    await moveWithTypedStart(user, agendaItemOf(ORCHARD.name));
    // Focus moves when the closed dialog's effects are cleaned up, after the commit that removes it.
    await waitFor(() => {
      expect(screen.getByText(HELD_TEXT)).toHaveFocus();
    });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(HELD_TEXT).closest("dialog")).toBeNull();
  });

  it("a cancel answered 409 visit cancelled, re-read as Cancelled: the refusal text outside the dialog has focus", async () => {
    const user = await openMyDay(
      [FIRST, SECOND],
      [
        {
          route: cancelUrl(FIRST),
          reply: { status: 409, body: { detail: "visit cancelled" } },
          after: [{ ...FIRST, state: "cancelled" }, SECOND],
        },
      ],
    );
    await user.click(within(card()).getByRole("button", { name: /^Usuń wizytę/ }));
    const dialog = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
    await waitFor(() => {
      expect(screen.getByText(CANCELLED_TEXT)).toHaveFocus();
    });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("R-03: the refusal text outside a dialog does not outlive a later change in the same list", () => {
  const cancelRefused: Change = {
    route: cancelUrl(FIRST),
    reply: { status: 409, body: { detail: "visit cancelled" } },
    after: [{ ...FIRST, state: "cancelled" }, SECOND],
  };

  async function refuseCancelOfFirst(changes: readonly Change[]) {
    const user = await openMyDay([FIRST, SECOND], [cancelRefused, ...changes]);
    await user.click(within(card()).getByRole("button", { name: /^Usuń wizytę/ }));
    const dialog = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
    await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
    // The cancelled visit leaves the card; the other one is the next visit now.
    await waitFor(() => {
      expect(within(card()).getByRole("heading", { name: ORCHARD.name })).toBeVisible();
    });
    expect(screen.getByText(CANCELLED_TEXT)).toBeVisible();
    return user;
  }

  it("a later successful move of another visit removes the earlier refusal text", async () => {
    const moved: Visit = { ...SECOND, starts_at: "2026-10-24T16:30:00Z", ends_at: "2026-10-24T17:00:00Z" };
    const user = await refuseCancelOfFirst([
      {
        route: moveUrl(SECOND),
        reply: { status: 200, body: moved },
        after: [{ ...FIRST, state: "cancelled" }, moved],
      },
    ]);
    await moveWithTypedStart(user, card());
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(screen.queryByText(CANCELLED_TEXT)).not.toBeInTheDocument();
  });

  it("another visit's dialog closed by the user removes the earlier refusal text", async () => {
    const user = await refuseCancelOfFirst([]);
    await user.click(within(card()).getByRole("button", { name: /^Zmień termin/ }));
    const dialog = screen.getByRole("dialog", { name: "Zmień termin wizyty" });
    await user.click(within(dialog).getByRole("button", { name: "Zamknij" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByText(CANCELLED_TEXT)).not.toBeInTheDocument();
  });

  it("contrast: with no later change the refusal text stays", async () => {
    await refuseCancelOfFirst([]);

    expect(screen.getByText(CANCELLED_TEXT)).toBeVisible();
    expect(screen.getByText(CANCELLED_TEXT).closest("dialog")).toBeNull();
  });
});

describe("R-01 edge: a dialog hidden by a failed re-read stays closed", () => {
  it("re-read fails, then the retry lists the visit still Planned: no dialog comes back and the refusal text stays outside", async () => {
    let failing = false;
    const list: ReplySource = () =>
      Promise.resolve<VisitReply>(
        failing ? { status: 500, body: { detail: "storage unavailable" } } : listed(FIRST, SECOND),
      );
    clockAt("2026-10-24T12:00:00Z");
    stubVisitApi({
      [`GET ${periodUrl(TODAY, "2026-10-28")}`]: list,
      [`GET ${periodUrl(TODAY, TODAY)}`]: list,
      [moveUrl(SECOND)]: () => {
        failing = true;
        return Promise.resolve<VisitReply>({ status: 409, body: { detail: "restore it first" } });
      },
    });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    window.history.replaceState(null, "", MY_DAY);
    render(
      <SessionContext value={{ subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] }}>
        <App />
      </SessionContext>,
    );
    await screen.findByRole("article", { name: "Najbliższa wizyta" });
    await moveWithTypedStart(user, agendaItemOf(ORCHARD.name));
    await screen.findByText("Nie udało się wczytać wizyt.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    failing = false;
    await user.click(screen.getByRole("button", { name: "Spróbuj ponownie" }));
    await waitFor(() => {
      expect(within(agendaItemOf(ORCHARD.name)).getByRole("button", { name: /^Zmień termin/ })).toBeVisible();
    });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(RESTORE_TEXT)).toBeVisible();
    expect(screen.getByText(RESTORE_TEXT).closest("dialog")).toBeNull();
  });
});
