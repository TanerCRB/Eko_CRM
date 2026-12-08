import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { AccountPanel } from "../src/features/session/AccountPanel";

// EKO-1-42 K-05, added by QA: the unnamed avatar's placeholder is a drawing, and the existing
// helper finds "the first element hidden from assistive technology", which for an unnamed session
// is the drawing itself (every icon is hidden). So the avatar around it losing `aria-hidden` went
// unnoticed for that case. Here the avatar is the element that holds the placeholder and comes
// before the name, and it is the one that must be hidden. Contrast: a named session's avatar is
// the same element, holding letters instead of the drawing.

afterEach(() => {
  document.body.innerHTML = "";
});

function avatarHolding(region: HTMLElement, content: (avatar: Element) => boolean): Element {
  const name = within(region).getByText(/Zalogowany użytkownik|Anna Nowak/);
  const before = Array.from(region.querySelectorAll("*")).filter(
    (element) =>
      element.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING &&
      !element.contains(name) &&
      content(element),
  );
  const avatar = before[0];
  if (avatar === undefined) {
    throw new Error("no avatar before the name");
  }
  return avatar;
}

describe("K-05 (QA): the avatar element itself is hidden, with or without a name", () => {
  it.each([
    ["null", null],
    ["blank", "   "],
  ])("a %s name: the element holding the placeholder is hidden from assistive technology", (_label, name) => {
    render(<AccountPanel session={{ subject: "zz-sub", name, roles: ["rep"] }} />);
    const region = screen.getByRole("region", { name: "Konto" });

    const avatar = avatarHolding(region, (element) => element.tagName !== "svg" && element.querySelector("svg") !== null);
    expect(avatar).toHaveAttribute("aria-hidden", "true");
    expect(avatar.textContent).toBe("");
  });

  it("contrast: a named session's avatar is hidden and holds the letters, no drawing", () => {
    render(<AccountPanel session={{ subject: "zz-sub", name: "Anna Nowak", roles: ["rep"] }} />);
    const region = screen.getByRole("region", { name: "Konto" });

    const avatar = avatarHolding(region, (element) => element.textContent === "AN");
    expect(avatar).toHaveAttribute("aria-hidden", "true");
    expect(avatar.querySelector("svg")).toBeNull();
  });
});
