import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import type { Visit } from "../../../src/api/visits";
import fieldLines from "../../../src/assets/field-lines.svg";
import mark from "../../../src/assets/mark.svg";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { declared, ruleMatches, styleRules } from "../../support/cssom";
import { FARM, listed, ORCHARD, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 K-03: the next-visit card, and only it, carries the shipped field-lines asset as a
// decorative image no assistive technology is given; the card's name, content and actions and the
// rule "only today, only the first Planned visit" are unchanged. Synthetic values only (ADR-0005).
inDeviceZone();

const TODAY = "2026-10-24";
const CARD = "Najbliższa wizyta";
const HELD = visit("2026-10-24T08:00:00Z", "2026-10-24T09:00:00Z", "held", ORCHARD);
const PLANNED = visit("2026-10-24T13:00:00Z", "2026-10-24T14:00:00Z", "planned", FARM, "Łąkowa 3");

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

function openMyDay(...items: Visit[]) {
  clockAt("2026-10-24T12:00:00Z");
  stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: listed(...items),
    [`GET ${periodUrl(TODAY, TODAY)}`]: listed(...items),
  });
  window.history.replaceState(null, "", "/moj-dzien");
  render(
    <SessionContext value={{ subject: "synthetic-subject-0410", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
}

// Either shape the criterion allows: an image element whose source is the bundled module, or a
// stylesheet rule matching the element whose background references it.
function flourishImages(scope: ParentNode, source: string): HTMLImageElement[] {
  return Array.from(scope.querySelectorAll("img")).filter((image) => image.getAttribute("src") === source);
}

function flourishRules(element: Element, source: string) {
  return styleRules().filter((rule) => {
    if (!ruleMatches(rule, element)) return false;
    const background = `${declared(rule, "background") ?? ""} ${declared(rule, "background-image") ?? ""}`;
    return background.includes(source) || background.includes("field-lines.svg");
  });
}

function carriesFlourish(element: Element): boolean {
  return flourishImages(element, fieldLines).length > 0 || flourishRules(element, fieldLines).length > 0;
}

describe("K-03: the next-visit card carries the field-lines flourish, decorative only", () => {
  it("the card holds the bundled field-lines image, hidden from assistive technology", async () => {
    openMyDay(HELD, PLANNED);
    const card = await screen.findByRole("article", { name: CARD });

    expect(carriesFlourish(card)).toBe(true);
    for (const image of flourishImages(card, fieldLines)) {
      expect(image.getAttribute("alt") === "" || image.getAttribute("aria-hidden") === "true").toBe(true);
    }
    expect(within(card).queryByRole("img")).toBeNull();
    expect(card).toHaveAccessibleName(CARD);
  });

  it("the source is the same-origin bundled file, not a data: URI, an external URL or mark.svg", async () => {
    openMyDay(HELD, PLANNED);
    const card = await screen.findByRole("article", { name: CARD });

    expect(fieldLines.startsWith("data:")).toBe(false);
    expect(/^https?:\/\//.test(fieldLines)).toBe(false);
    expect(flourishImages(card, mark)).toEqual([]);
    for (const image of within(card).queryAllByRole("presentation", { hidden: true })) {
      expect(image.getAttribute("src")).not.toBe(mark);
    }
  });

  it("the card's content and actions are unchanged", async () => {
    openMyDay(HELD, PLANNED);
    const card = await screen.findByRole("article", { name: CARD });

    expect(within(card).getByRole("heading", { name: FARM.name })).toBeVisible();
    expect(within(card).getByText("15:00 – 16:00")).toBeVisible();
    expect(within(card).getByText("Łąkowa 3")).toBeVisible();
    expect(within(card).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Zmień termin",
      "Usuń wizytę",
    ]);
    expect(within(card).getAllByRole("link")).toHaveLength(1);
  });

  it("markup in the address still renders as text and plants no image", async () => {
    openMyDay({ ...PLANNED, own_address: "<img src=x onerror=alert(1)> Łąkowa 3" });
    const card = await screen.findByRole("article", { name: CARD });

    expect(within(card).getByText("<img src=x onerror=alert(1)> Łąkowa 3")).toBeVisible();
    expect(document.querySelector("img[src='x']")).toBeNull();
  });
});

describe("K-03: contrasts — nowhere else", () => {
  it("an agenda row of the same day carries no field-lines reference", async () => {
    openMyDay(HELD, PLANNED);
    await screen.findByRole("article", { name: CARD });
    const agenda = screen.getByRole("list", { name: "Agenda dnia" });

    for (const row of within(agenda).getAllByRole("listitem")) {
      expect(carriesFlourish(row)).toBe(false);
      for (const inner of Array.from(row.querySelectorAll("*"))) {
        expect(flourishRules(inner, fieldLines)).toEqual([]);
      }
    }
  });

  it("a day with no Planned visit has no card and no flourish anywhere on the screen", async () => {
    openMyDay(HELD, { ...PLANNED, state: "held" });
    await screen.findByRole("list", { name: "Agenda dnia" });

    expect(screen.queryByRole("article", { name: CARD })).toBeNull();
    expect(flourishImages(document, fieldLines)).toEqual([]);
    expect(Array.from(document.body.querySelectorAll("*")).some(carriesFlourish)).toBe(false);
  });
});
