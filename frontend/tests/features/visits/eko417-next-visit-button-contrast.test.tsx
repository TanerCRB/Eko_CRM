import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import "../../../src/styles/tokens.css";
import "../../../src/styles/tokens-shell.css";
import "../../../src/styles/shell.css";
import { App } from "../../../src/App";
import { pageNavigation } from "../../../src/api/navigation";
import { SessionContext } from "../../../src/features/session/sessionContext";
import { messages } from "../../../src/i18n/pl";
import { declared, ruleMatches, styleRules, type FoundRule } from "../../support/cssom";
import { FARM, listed, ORCHARD, periodUrl, stubVisitApi, visit } from "../../support/visits-http";
import { clockAt, inDeviceZone } from "../../support/zone";

// EKO-4-17 (#432): the delete button of the next-visit card is readable on the card's forest
// background, at rest and on hover, and so is the focus ring of the card's controls (WCAG 1.4.3,
// 1.4.11). jsdom paints nothing, so the colours are resolved from the shipped rules. Synthetic
// values only (ADR-0005).
inDeviceZone();

type State = ":hover" | ":focus-visible";
type Rgba = [number, number, number, number];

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

// Classes and pseudo-classes, then element names: enough for the selectors these controls match.
function specificity(selector: string): number {
  const classes = selector.match(/[.:][\w-]+/g)?.length ?? 0;
  const elements = selector.match(/(^|\s)[a-z][\w-]*/g)?.length ?? 0;
  return classes * 100 + elements;
}

// The value that wins the cascade for `element` in `state`; the first property name declared by a
// rule counts, so a longhand is listed before its shorthand.
function winning(element: Element, properties: string[], state?: State): string | null {
  let best: { weight: number; value: string } | null = null;
  for (const rule of styleRules().filter((found) => found.media === null)) {
    const value = properties.map((name) => declared(rule, name)).find((found) => found !== null);
    if (value === undefined) continue;
    for (const part of rule.selector.split(",")) {
      const selector = part.trim();
      // The state is taken as given; a bare `:hover` stands for any element.
      const plain =
        state === undefined
          ? selector
          : selector.replace(new RegExp(`(^|\\s)${state}`, "g"), "$1*").replaceAll(state, "");
      const asRule: FoundRule = { ...rule, selector: plain };
      if (/:(hover|focus|disabled)/.test(plain) || !ruleMatches(asRule, element)) continue;
      const weight = specificity(selector);
      if (best === null || weight >= best.weight) best = { weight, value };
    }
  }
  return best?.value ?? null;
}

function rgba(value: string): Rgba {
  const token = /var\((--[\w-]+)\)/.exec(value)?.[1];
  if (token !== undefined) {
    const root = styleRules().filter((rule) => rule.selector === ":root");
    const set = root.map((rule) => declared(rule, token)).filter((found) => found !== null).at(-1);
    if (set === undefined) throw new Error(`no value for ${token}`);
    return rgba(set);
  }
  if (value === "transparent") return [0, 0, 0, 0];
  const hex = /#([0-9a-f]{3,8})\b/i.exec(value)?.[1];
  if (hex === undefined) throw new Error(`not a colour: ${value}`);
  const full = hex.length < 6 ? hex.replace(/./g, "$&$&") : hex;
  const channel = (at: number) => parseInt(full.slice(at, at + 2), 16);
  return [channel(0), channel(2), channel(4), full.length === 8 ? channel(6) / 255 : 1];
}

function over(top: Rgba, below: Rgba): Rgba {
  const mix = (at: 0 | 1 | 2) => top[at] * top[3] + below[at] * (1 - top[3]);
  return [mix(0), mix(1), mix(2), 1];
}

function contrast(one: Rgba, other: Rgba): number {
  const luminance = (colour: Rgba) => {
    const linear = (channel: number) => {
      const share = channel / 255;
      return share <= 0.04045 ? share / 12.92 : ((share + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * linear(colour[0]) + 0.7152 * linear(colour[1]) + 0.0722 * linear(colour[2]);
  };
  const [light, dark] = [luminance(one), luminance(other)].sort((a, b) => b - a) as [number, number];
  return (light + 0.05) / (dark + 0.05);
}

function colour(element: Element, properties: string[], state?: State): Rgba {
  const value = winning(element, properties, state);
  if (value === null) throw new Error(`no ${properties.join("/")} on ${element.className}`);
  return rgba(value);
}

function textContrast(button: Element, behind: Rgba, state?: State): number {
  const background = over(colour(button, ["background-color", "background"], state), behind);
  return contrast(colour(button, ["color"], state), background);
}

async function openMyDay() {
  clockAt("2026-10-24T08:00:00Z");
  const next = visit("2026-10-24T09:00:00Z", "2026-10-24T10:00:00Z", "planned", FARM);
  const later = visit("2026-10-24T12:00:00Z", "2026-10-24T13:00:00Z", "planned", ORCHARD);
  stubVisitApi({
    [`GET ${periodUrl("2026-10-24", "2026-10-28")}`]: listed(next, later),
    [`GET ${periodUrl("2026-10-24", "2026-10-24")}`]: listed(next, later),
  });
  window.history.replaceState(null, "", "/moj-dzien");
  render(
    <SessionContext value={{ subject: "synthetic-subject-0417", name: "Anna Testowa", roles: ["rep"] }}>
      <App />
    </SessionContext>,
  );
  const card = await screen.findByRole("article", { name: "Najbliższa wizyta" });
  return { card, forest: colour(card, ["background-color", "background"]) };
}

describe("#432: the next-visit card's controls are visible on forest", () => {
  it("the delete button's text has 4.5:1 at rest and on hover", async () => {
    const { card, forest } = await openMyDay();
    const remove = within(card).getByRole("button", { name: /^Usuń/ });

    expect(textContrast(remove, forest)).toBeGreaterThanOrEqual(4.5);
    expect(textContrast(remove, forest, ":hover")).toBeGreaterThanOrEqual(4.5);
  });

  it("the focus ring of every control in the card has 3:1", async () => {
    const { card, forest } = await openMyDay();
    const controls = [...within(card).getAllByRole("button"), ...within(card).getAllByRole("link")];

    expect(controls.length).toBeGreaterThanOrEqual(3);
    for (const control of controls) {
      const ring = colour(control, ["outline-color", "outline"], ":focus-visible");
      expect(contrast(ring, forest)).toBeGreaterThanOrEqual(3);
    }
  });

  it("contrast: the same button in the agenda, on paper, stays readable", async () => {
    await openMyDay();
    const remove = within(screen.getByRole("list", { name: messages.visit.agenda })).getByRole("button", { name: /^Usuń/ });
    const paper: Rgba = [255, 255, 255, 1];

    expect(textContrast(remove, paper)).toBeGreaterThanOrEqual(4.5);
    expect(textContrast(remove, paper, ":hover")).toBeGreaterThanOrEqual(4.5);
  });
});
