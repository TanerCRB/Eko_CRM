import { render, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { ActionCard } from "../../../src/components/ActionCard";
import { declared, rulesFor } from "../../support/cssom";
import { FARM, listed, ORCHARD, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-14 (#361): a name or address with no break opportunity wraps inside the next-visit card,
// the agenda and an action card instead of being clipped. jsdom lays nothing out, so the inherited
// `overflow-wrap` is read from the shipped rules. Synthetic values only (ADR-0005).
inDeviceZone();

const NAME = "Gospodarstwo".repeat(12);
const ADDRESS = "bardzodlugiadres".repeat(10);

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

// `overflow-wrap` inherits: the nearest element that declares it decides.
function wrapOf(element: Element): string | null {
  for (let at: Element | null = element; at !== null; at = at.parentElement) {
    const rule = rulesFor(at, "overflow-wrap", null).at(-1);
    if (rule !== undefined) {
      return declared(rule, "overflow-wrap");
    }
  }
  return null;
}

describe("#361: long unbroken text wraps", () => {
  it("in the next-visit card and in an agenda row, name and address", async () => {
    clockAt("2026-10-24T08:00:00Z");
    const next = visit("2026-10-24T09:00:00Z", "2026-10-24T10:00:00Z", "planned", { ...FARM, name: NAME }, ADDRESS);
    const later = visit(
      "2026-10-24T12:00:00Z",
      "2026-10-24T13:00:00Z",
      "planned",
      { ...ORCHARD, name: `${NAME}2` },
      `${ADDRESS}2`,
    );
    stubVisitApi({
      [`GET ${periodUrl("2026-10-24", "2026-10-28")}`]: listed(next, later),
      [`GET ${periodUrl("2026-10-24", "2026-10-24")}`]: listed(next, later),
    });
    window.history.replaceState(null, "", "/moj-dzien");
    render(<App />);
    await screen.findByRole("article", { name: "Najbliższa wizyta" });

    for (const text of [NAME, ADDRESS, `${NAME}2`, `${ADDRESS}2`]) {
      expect([text, wrapOf(screen.getByText(text))]).toEqual([text, "anywhere"]);
    }
  });

  it("in an action card's owner and author", () => {
    render(
      <ActionCard
        description="Zadzwonić"
        status="todo"
        statusLabel="Do zrobienia"
        dueDate={null}
        overdue={false}
        ownerName={NAME}
        authorName={`${NAME}2`}
        byManager={false}
      />,
    );

    expect(wrapOf(screen.getByText(new RegExp(`${NAME}$`)))).toBe("anywhere");
    expect(wrapOf(screen.getByText(new RegExp(`${NAME}2$`)))).toBe("anywhere");
  });
});
