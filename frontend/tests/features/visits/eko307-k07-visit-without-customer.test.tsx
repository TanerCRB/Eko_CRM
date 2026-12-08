import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit, VisitCustomer } from "../../../src/api/visits";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { noteList, stubNoteApi, visitNotesUrl } from "../../support/notes-http";
import { FARM, listed, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-3-07 K-07: a visit answer whose customer values are withheld (G-6 A: the caller's scope
// lacks the customer, so `name` and the address parts are null and only `id` is set) renders in
// the visit view, My day and the Visits week. Presentation only: K-05 proves the server withholds
// them. Device in New York, synthetic values only (ADR-0005).
inDeviceZone();

const NAME = "Gospodarstwo Pod Lipą";
const NAMED: VisitCustomer = { ...FARM, name: NAME };
const WITHHELD: VisitCustomer = {
  id: FARM.id,
  name: null,
  street: null,
  postal_code: null,
  town: null,
  voivodeship: null,
  county: null,
};

const REP: SessionInfo = { subject: "synthetic-rep-0307", name: "Anna Testowa", roles: ["rep"] };

// Friday 20 November 2026, 09:00 Warsaw.
const NOW = "2026-11-20T08:00:00Z";
const STRIP = periodUrl("2026-11-20", "2026-11-24");
const TODAY = periodUrl("2026-11-20", "2026-11-20");
const WEEK = periodUrl("2026-11-16", "2026-11-22");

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

function open(path: string) {
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={REP}>
      <App />
    </SessionContext>,
  );
}

// An absent value printed as text or into an accessible name.
const ARTEFACT = /\bnull\b|\bundefined\b/;

function expectNoArtefact(root: HTMLElement) {
  expect(root.textContent).not.toMatch(ARTEFACT);
  for (const element of Array.from(root.querySelectorAll("[aria-label]"))) {
    expect(element.getAttribute("aria-label")).not.toMatch(ARTEFACT);
  }
  for (const heading of within(root).queryAllByRole("heading")) {
    expect(heading.textContent.trim()).not.toBe("");
  }
}

// Today 15:00–16:00 Warsaw: a Planned visit, so its actions (and their accessible names) are offered.
function plannedToday(customer: VisitCustomer): Visit {
  return visit("2026-11-20T14:00:00Z", "2026-11-20T15:00:00Z", "planned", customer);
}

// Wednesday 18 November, 10:00–11:00 Warsaw: an ended visit, as the old owner's retained one.
function heldEarlier(customer: VisitCustomer): Visit {
  return visit("2026-11-18T09:00:00Z", "2026-11-18T10:00:00Z", "held", customer);
}

describe("K-07: a visit with no customer values renders without a name and without artefacts", () => {
  it("the visit view shows the visit, no customer name and no empty heading", async () => {
    clockAt(NOW);
    const shown = heldEarlier(WITHHELD);
    stubNoteApi({
      [`GET /api/visits/${shown.id}`]: { status: 200, body: shown },
      [`GET ${visitNotesUrl(shown.id)}`]: noteList(),
    });
    open(`/wizyty/${shown.id}`);

    expect(await screen.findByText("10:00 – 11:00", { exact: false })).toBeVisible();
    expect(screen.getByText("Odbyta")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(NAME)).toBeNull();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Dane klienta niedostępne");
    // A-02: not "Nie podano adresu", which would claim the customer has none.
    expect(screen.getByText("Adres klienta niedostępny")).toBeVisible();
    expect(screen.queryByText("Nie podano adresu")).toBeNull();
    expectNoArtefact(document.body);
  });

  it("contrast: the same visit view given the customer's name shows the name", async () => {
    clockAt(NOW);
    const shown = heldEarlier(NAMED);
    stubNoteApi({
      [`GET /api/visits/${shown.id}`]: { status: 200, body: shown },
      [`GET ${visitNotesUrl(shown.id)}`]: noteList(),
    });
    open(`/wizyty/${shown.id}`);

    expect(
      await screen.findByRole("heading", { level: 1, name: NAME }),
    ).toBeVisible();
    expect(screen.queryByText("Dane klienta niedostępne")).toBeNull();
  });

  it("My day lists the visit with its time and actions, and no name or artefact", async () => {
    clockAt(NOW);
    const shown = plannedToday(WITHHELD);
    stubVisitApi({
      [`GET ${STRIP}`]: listed(shown),
      [`GET ${TODAY}`]: listed(shown),
    });
    open("/moj-dzien");

    expect(await screen.findByText("15:00 – 16:00")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(NAME)).toBeNull();
    expect(screen.getByRole("button", { name: /^Zmień termin/ })).toBeVisible();
    expectNoArtefact(document.body);
  });

  it("the Visits week lists the visit with its time, and no name or artefact", async () => {
    clockAt(NOW);
    const shown = heldEarlier(WITHHELD);
    stubVisitApi({ [`GET ${WEEK}`]: listed(shown) });
    open("/wizyty");

    const board = await screen.findByRole("region", { name: "Wizyty w tygodniu" });
    expect(await within(board).findByText("10:00 – 11:00")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText(NAME)).toBeNull();
    expectNoArtefact(document.body);
  });
});
