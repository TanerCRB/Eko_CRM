import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  CUSTOMERS_URL,
  FARM,
  listed,
  ORCHARD,
  periodUrl,
  stubVisitApi,
  visit,
  VISITS_URL,
  type ReplySource,
} from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-14 (#276): a caller holding both `rep` and `manager` plans only for its own customers and
// sees its own visits on My day; a refusal of another rep's customer says so. A caller holding one
// role sends what it always sent. Synthetic values only (ADR-0005).
inDeviceZone();

const SUBJECT = "synthetic-subject&0414";
const OWN_CUSTOMERS = `${CUSTOMERS_URL}?${new URLSearchParams({ owner: SUBJECT }).toString()}`;
const NOT_OWN =
  "Ten klient należy do innego handlowca. Wizytę u niego może zaplanować tylko jego opiekun.";
const ROLE_REFUSED = "Twoje konto nie może planować wizyt.";
const TODAY = "2026-10-24";
const STRIP = periodUrl(TODAY, "2026-10-28");
const DAY = periodUrl(TODAY, TODAY);
const OWN = visit("2026-10-24T12:00:00Z", "2026-10-24T13:00:00Z", "planned", FARM);
const OTHERS = visit("2026-10-24T10:00:00Z", "2026-10-24T11:00:00Z", "planned", ORCHARD);

const farm = { id: FARM.id, name: FARM.name, country: "PL", archived: false };
const orchard = { id: ORCHARD.id, name: ORCHARD.name, country: "PL", archived: false };

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  clockAt("2026-10-24T08:00:00Z");
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(path: string, roles: SessionInfo["roles"], create?: ReplySource) {
  const routes: Record<string, ReplySource> = {
    [`GET ${CUSTOMERS_URL}`]: { status: 200, body: { items: [farm, orchard] } },
    [`GET ${OWN_CUSTOMERS}`]: { status: 200, body: { items: [farm] } },
    [`GET ${STRIP}`]: listed(OTHERS, OWN),
    [`GET ${DAY}`]: listed(OTHERS, OWN),
    [`GET ${STRIP}&own=true`]: listed(OWN),
    [`GET ${DAY}&own=true`]: listed(OWN),
  };
  if (create !== undefined) {
    routes[`POST ${VISITS_URL}`] = create;
  }
  const { calls } = stubVisitApi(routes);
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={{ subject: SUBJECT, name: "Anna Testowa", roles }}>
      <App />
    </SessionContext>,
  );
  return calls;
}

describe("#276: the plan form's customers", () => {
  it("rep and manager: only the caller's own customers are asked for and offered", async () => {
    const calls = open("/wizyty/nowa", ["rep", "manager"]);

    expect(await screen.findByRole("option", { name: FARM.name })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: ORCHARD.name })).not.toBeInTheDocument();
    expect(calls.map((call) => call.url)).toEqual([OWN_CUSTOMERS]);
  });

  it.each([[["rep"]], [["manager"]]] as const)("contrast, %j alone: no owner is sent", async (roles) => {
    const calls = open("/wizyty/nowa", [...roles]);

    expect(await screen.findByRole("option", { name: ORCHARD.name })).toBeInTheDocument();
    expect(calls.map((call) => call.url)).toEqual([CUSTOMERS_URL]);
  });

  it.each([
    [["rep", "manager"], NOT_OWN, ROLE_REFUSED],
    [["rep"], ROLE_REFUSED, NOT_OWN],
    [["manager"], ROLE_REFUSED, NOT_OWN],
  ] as const)("a 403 to %j says %s", async (roles, shown, absent) => {
    open("/wizyty/nowa", [...roles], { status: 403, body: { detail: "not permitted" } });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
    await screen.findByRole("option", { name: FARM.name });
    await user.selectOptions(screen.getByLabelText(/^Klient/), FARM.name);
    await user.click(screen.getByRole("button", { name: "Zaplanuj wizytę" }));

    expect(await screen.findByText(shown)).toBeVisible();
    expect(screen.queryByText(absent)).not.toBeInTheDocument();
  });
});

describe("#276: My day", () => {
  it("rep and manager: the next visit and the counts are the caller's own", async () => {
    const calls = open("/moj-dzien", ["rep", "manager"]);

    const card = await screen.findByRole("article", { name: "Najbliższa wizyta" });
    expect(card).toHaveTextContent(FARM.name);
    expect(await screen.findByText("1 wizyta")).toBeVisible();
    expect(screen.queryByText(ORCHARD.name)).not.toBeInTheDocument();
    expect(calls.map((call) => call.url).sort()).toEqual([`${DAY}&own=true`, `${STRIP}&own=true`]);
  });

  it.each([[["rep"]], [["manager"]]] as const)(
    "contrast, %j alone: the unnarrowed period is asked for",
    async (roles) => {
      const calls = open("/moj-dzien", [...roles]);

      const card = await screen.findByRole("article", { name: "Najbliższa wizyta" });
      expect(card).toHaveTextContent(ORCHARD.name);
      expect(calls.map((call) => call.url).sort()).toEqual([DAY, STRIP]);
    },
  );
});
