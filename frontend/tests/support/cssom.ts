// jsdom has no layout engine and evaluates no width media query, so layout rules are read from the
// CSSOM the imported stylesheets (vitest `css: true`) inject into the document.

export interface FoundRule {
  // Selector text of one style rule, as the stylesheet wrote it.
  selector: string;
  // The enclosing media condition with whitespace normalised, `null` for a top-level rule.
  media: string | null;
  // Position in document order across every sheet, so a test can check which rule wins a tie.
  order: number;
  cssText: string;
}

function normalise(text: string): string {
  return text.replace(/\s+/g, " ").trim();
}

function walk(rules: CSSRuleList, media: string | null, found: FoundRule[]): void {
  for (const rule of Array.from(rules)) {
    if (rule instanceof CSSMediaRule) {
      walk(rule.cssRules, normalise(rule.media.mediaText), found);
    } else if (rule instanceof CSSStyleRule) {
      found.push({ selector: rule.selectorText, media, order: found.length, cssText: rule.cssText });
    }
  }
}

export function styleRules(): FoundRule[] {
  const found: FoundRule[] = [];
  for (const sheet of Array.from(document.styleSheets)) {
    walk(sheet.cssRules, null, found);
  }
  return found;
}

// Whether one of the rule's selectors matches the element; a pseudo-element selector matches the
// element it decorates.
export function ruleMatches(rule: FoundRule, element: Element): boolean {
  return rule.selector.split(",").some((part) => {
    const base = part.replace(/::?(after|before)\b/g, "").trim();
    return base !== "" && element.matches(base);
  });
}

// The value a declaration sets, read from the rule's text so properties jsdom does not model
// (grid tracks, backgrounds) are still seen.
export function declared(rule: FoundRule, property: string): string | null {
  const body = rule.cssText.slice(rule.cssText.indexOf("{") + 1, rule.cssText.lastIndexOf("}"));
  let value: string | null = null;
  for (const declaration of body.split(/;(?![^(]*\))/)) {
    const colon = declaration.indexOf(":");
    if (colon > 0 && declaration.slice(0, colon).trim() === property) {
      value = normalise(declaration.slice(colon + 1));
    }
  }
  return value;
}

// The rules for `element` declaring `property` under exactly `media` (`null` = top level), in
// document order.
export function rulesFor(element: Element, property: string, media: string | null): FoundRule[] {
  return styleRules().filter(
    (rule) => rule.media === media && ruleMatches(rule, element) && declared(rule, property) !== null,
  );
}

// Grid tracks split at top-level spaces: "minmax(0, 1.8fr) minmax(290px, 1fr)" gives two.
export function tracks(value: string): string[] {
  const found: string[] = [];
  let depth = 0;
  let current = "";
  for (const character of value) {
    if (character === "(") depth += 1;
    if (character === ")") depth -= 1;
    if (character === " " && depth === 0) {
      if (current !== "") found.push(current);
      current = "";
    } else {
      current += character;
    }
  }
  if (current !== "") found.push(current);
  return found;
}

// The flexible share of one track, e.g. 1.8 for "minmax(0, 1.8fr)"; `null` when it has none.
export function fraction(track: string): number | null {
  const match = /(\d+(?:\.\d+)?)fr/.exec(track);
  return match?.[1] === undefined ? null : Number(match[1]);
}
