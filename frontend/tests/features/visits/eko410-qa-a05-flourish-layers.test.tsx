import { render, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import fieldLines from "../../../src/assets/field-lines.svg";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { declared, rulesFor } from "../../support/cssom";
import { FARM, listed, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-10 A-05 (accepted at gate 2): the flourish image is layered behind the card's content -
// the card isolates its stacking context, the image sits at z-index -1 - and takes no clicks.
// jsdom has no painting or hit-testing, so the rules matching the rendered elements are read from
// the CSSOM; that the card's controls really stay clickable over it is K-07. Synthetic values
// only (ADR-0005).
inDeviceZone();

const TODAY = "2026-10-24";
const CARD = "Najbliższa wizyta";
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

async function card(): Promise<{ card: HTMLElement; image: HTMLImageElement }> {
  clockAt("2026-10-24T12:00:00Z");
  stubVisitApi({
    [`GET ${periodUrl(TODAY, "2026-10-28")}`]: listed(PLANNED),
    [`GET ${periodUrl(TODAY, TODAY)}`]: listed(PLANNED),
  });
  window.history.replaceState(null, "", "/moj-dzien");
  render(
    <SessionContext value={{ subject: "synthetic-subject-0410", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  const found = await screen.findByRole("article", { name: CARD });
  const image = Array.from(found.querySelectorAll("img")).find((img) => img.getAttribute("src") === fieldLines);
  if (image === undefined) throw new Error("no flourish image in the card");
  return { card: found, image };
}

// The value the last top-level rule matching `element` declares for `property`.
function last(element: Element, property: string): string | null {
  const found = rulesFor(element, property, null);
  const rule = found[found.length - 1];
  return rule === undefined ? null : declared(rule, property);
}

describe("A-05: the flourish sits behind the card's content and takes no clicks", () => {
  it("the image's rule declares pointer-events: none", async () => {
    const { image } = await card();
    expect(last(image, "pointer-events")).toBe("none");
  });

  it("the image's rule declares z-index: -1 with a position that makes it apply", async () => {
    const { image } = await card();
    expect(last(image, "z-index")).toBe("-1");
    expect(last(image, "position")).toBe("absolute");
  });

  it("the card's rule declares isolation: isolate, so z-index -1 stays inside the card", async () => {
    const { card: found } = await card();
    expect(last(found, "isolation")).toBe("isolate");
  });
});
