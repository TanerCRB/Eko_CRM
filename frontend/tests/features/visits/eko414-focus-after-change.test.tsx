import { act, render, screen, waitFor, within } from "@testing-library/react";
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
  type ReplySource,
  type VisitReply,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-14 (#302): when the re-read after a successful change takes the focused action button away,
// focus goes to the same action where the visit is listed now, else to a stable element of that
// list, never to <body>. Focus the user has moved meanwhile is left alone. Synthetic values only.
inDeviceZone();

const TODAY = "2026-10-24";
const DAY = periodUrl(TODAY, TODAY);
const STRIP = periodUrl(TODAY, "2026-10-28");
const WEEK = periodUrl("2026-10-19", "2026-10-25");
const FIRST = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM);
const SECOND = visit("2026-10-24T15:00:00Z", "2026-10-24T16:00:00Z", "planned", ORCHARD);
const MOVED: Visit = {
  ...FIRST,
  starts_at: "2026-10-24T17:00:00Z",
  ends_at: "2026-10-24T18:00:00Z",
  moved: true,
};
const CANCELLED: Visit = { ...FIRST, state: "cancelled" };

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

// Every list read answers the visits as they stand; an accepted change alters them. `gate` holds
// back the reads that follow the change.
function open(path: string, gate: Promise<void> = Promise.resolve()) {
  let current: Visit[] = [FIRST, SECOND];
  let changed = false;
  const wait = () => (changed ? gate : Promise.resolve());
  const list: ReplySource = async () => {
    await wait();
    return listed(...current);
  };
  const accept = (after: Visit) => (): Promise<VisitReply> => {
    current = [after, SECOND];
    changed = true;
    return Promise.resolve({ status: 200, body: after });
  };
  stubVisitApi({
    [`GET ${DAY}`]: list,
    [`GET ${STRIP}`]: list,
    [`GET ${WEEK}`]: list,
    [`GET ${VISITS_URL}`]: list,
    [`GET ${VISITS_URL}/${FIRST.id}`]: async () => {
      await wait();
      return { status: 200, body: current[0] ?? FIRST };
    },
    [`GET ${VISITS_URL}/${FIRST.id}/notes`]: listed(),
    [`PUT ${VISITS_URL}/${FIRST.id}`]: accept(MOVED),
    [`POST ${VISITS_URL}/${FIRST.id}/cancel`]: accept(CANCELLED),
  });
  clockAt("2026-10-24T12:00:00Z");
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={{ subject: "synthetic-subject-0414", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  return userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
}

type User = ReturnType<typeof userEvent.setup>;

const REMOVE = new RegExp(`^Usuń wizytę.*${FARM.name}`);
const MOVE = new RegExp(`^Zmień termin.*${FARM.name}`);

async function cancelFirst(user: User) {
  await user.click(await screen.findByRole("button", { name: REMOVE }));
  const dialog = screen.getByRole("dialog", { name: "Usunąć wizytę?" });
  await user.click(within(dialog).getByRole("button", { name: "Odwołaj wizytę" }));
}

async function cancelledShown() {
  await screen.findByText("Odwołana");
  expect(screen.queryByRole("button", { name: REMOVE })).not.toBeInTheDocument();
}

describe("#302: focus after a successful change", () => {
  it("My day, a move from the card into the agenda: the same action in the agenda", async () => {
    const user = open("/moj-dzien");
    await user.click(await screen.findByRole("button", { name: MOVE }));
    await user.click(screen.getByRole("button", { name: "Zapisz zmiany" }));

    await waitFor(() => {
      const agenda = screen.getByRole("list", { name: "Agenda dnia" });
      expect(within(agenda).getByRole("button", { name: MOVE })).toHaveFocus();
    });
  });

  it("My day, a cancel: the day section's heading", async () => {
    const user = open("/moj-dzien");
    await cancelFirst(user);
    await cancelledShown();

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Dzisiejsze wizyty" })).toHaveFocus();
    });
  });

  it("the Visits week, a cancel: the week's region", async () => {
    const user = open("/wizyty");
    await cancelFirst(user);
    await cancelledShown();

    await waitFor(() => {
      expect(screen.getByRole("region", { name: "Wizyty w tygodniu" })).toHaveFocus();
    });
  });

  it("all visits, a cancel: the list's region", async () => {
    const user = open("/wizyty");
    await user.click(await screen.findByRole("button", { name: "Wszystkie wizyty" }));
    await cancelFirst(user);
    await cancelledShown();

    await waitFor(() => {
      expect(screen.getByRole("region", { name: "Wszystkie wizyty" })).toHaveFocus();
    });
  });

  it("one visit's view, a cancel: the visit's heading", async () => {
    const user = open(`/wizyty/${FIRST.id}`);
    await cancelFirst(user);
    await cancelledShown();

    await waitFor(() => {
      expect(screen.getByRole("heading", { level: 1, name: FARM.name })).toHaveFocus();
    });
  });

  it("contrast: focus the user moved before the re-read answered stays where it is", async () => {
    let release: () => void = () => undefined;
    const user = open(
      "/moj-dzien",
      new Promise<void>((settle) => {
        release = settle;
      }),
    );
    await cancelFirst(user);
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    const week = screen.getByRole("link", { name: "Pokaż tydzień" });
    act(() => {
      week.focus();
    });
    release();
    await cancelledShown();

    expect(week).toHaveFocus();
  });
});

describe("#302 with #275: a visit that ends while its action is in use", () => {
  const HELD_TEXT = "Ta wizyta już się odbyła, więc nie można zmienić jej terminu.";

  function openUntilEnd(save?: ReplySource) {
    const user = open("/moj-dzien");
    const ended = (): Promise<VisitReply> =>
      Promise.resolve(
        listed(
          { ...FIRST, state: Date.parse(FIRST.ends_at) <= Date.now() ? "held" : "planned" },
          SECOND,
        ),
      );
    stubVisitApi({
      [`GET ${DAY}`]: ended,
      [`GET ${STRIP}`]: ended,
      ...(save === undefined ? {} : { [`PUT ${VISITS_URL}/${FIRST.id}`]: save }),
    });
    return user;
  }

  async function passTheEnd() {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(121 * 60_000);
    });
    await screen.findByText("Odbyta");
  }

  it("a focused button that is gone hands focus to the day section's heading", async () => {
    openUntilEnd();
    const button = await screen.findByRole("button", { name: MOVE });
    act(() => {
      button.focus();
    });
    await passTheEnd();

    expect(screen.getByRole("heading", { name: "Dzisiejsze wizyty" })).toHaveFocus();
  });

  it("a focused link to the visit keeps focus where the visit is listed now", async () => {
    openUntilEnd();
    const name = new RegExp(`^Szczegóły i notatki.*${FARM.name}`);
    const link = await screen.findByRole("link", { name });
    act(() => {
      link.focus();
    });
    await passTheEnd();

    const agenda = screen.getByRole("list", { name: "Agenda dnia" });
    expect(within(agenda).getByRole("link", { name })).toHaveFocus();
  });

  it("a save still unanswered when the end closed its dialog leaves the reason standing if it fails", async () => {
    let answer: (reply: VisitReply) => void = () => undefined;
    const user = openUntilEnd(
      () =>
        new Promise<VisitReply>((settle) => {
          answer = settle;
        }),
    );
    await user.click(await screen.findByRole("button", { name: MOVE }));
    await user.click(screen.getByRole("button", { name: "Zapisz zmiany" }));
    await passTheEnd();
    await act(async () => {
      answer({ status: 500, body: { detail: "error" } });
      await vi.advanceTimersByTimeAsync(10);
    });

    expect(screen.getByText(HELD_TEXT)).toBeVisible();
  });

  it("an open dialog closed by the end says why, and that text takes focus", async () => {
    const user = openUntilEnd();
    await user.click(await screen.findByRole("button", { name: MOVE }));
    await passTheEnd();

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText(HELD_TEXT)).toHaveFocus();
  });
});
