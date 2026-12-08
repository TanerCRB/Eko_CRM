import { act, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { SessionInfo } from "../src/api/auth";
import { AccountPanel } from "../src/features/session/AccountPanel";
import { mount } from "../src/mount";
import { SESSION_URL, stubCalendarApp } from "./support/calendar-link-http";

// EKO-1-42 K-05: the profile block shows an initials avatar, hidden from assistive technology,
// before the display name; a letter-free placeholder when there is no name; and one role line by
// precedence (manager, then rep, then administrator). Display only: it gates nothing.

const ROLE_WORDS = ["Kierownik", "Handlowiec", "Administrator"];

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  document.body.innerHTML = "";
});

function profile(name: string | null, roles: SessionInfo["roles"] = ["rep"], subject = "synthetic-subject-0142") {
  render(<AccountPanel session={{ subject, name, roles }} />);
  return screen.getByRole("region", { name: "Konto" });
}

function avatarOf(region: HTMLElement): HTMLElement {
  const avatar = region.querySelector<HTMLElement>('[aria-hidden="true"]');
  if (avatar === null) {
    throw new Error("no avatar hidden from assistive technology in the profile");
  }
  return avatar;
}

function roleLines(region: HTMLElement): string[] {
  return ROLE_WORDS.flatMap((word) => within(region).queryAllByText(word).map((element) => element.textContent));
}

describe("K-05: the avatar", () => {
  it("is hidden from assistive technology, comes before the name and shows the initials", () => {
    const region = profile("Anna Nowak");

    const avatar = avatarOf(region);
    const name = within(region).getByText("Anna Nowak");
    expect(avatar).toHaveTextContent("AN");
    expect(avatar.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(avatar).not.toContainElement(name);
    expect(within(region).getByRole("button", { name: "Wyloguj się" })).toBeVisible();
  });

  it.each([
    ["Anna Nowak", "AN"],
    ["anna nowak", "AN"],
    ["  Anna   Nowak  ", "AN"],
    ["łucja żak", "ŁŻ"],
    ["Łucja Żak", "ŁŻ"],
    ["Anna", "A"],
    ["Jan Maria Kowalski", "JK"],
    ["𝒜nna Nowak", "𝒜N"],
  ])("%j gives %j", (name, initials) => {
    expect(avatarOf(profile(name)).textContent).toBe(initials);
  });

  it.each([
    ["null", null],
    ["blank", "   "],
  ])("a %s name gives a placeholder with no letters, neither ZU nor the subject's", (_label, name) => {
    const region = profile(name, ["rep"], "zz-sub");

    const avatar = avatarOf(region);
    expect(avatar.textContent).not.toMatch(/\p{L}/u);
    expect(avatar.textContent).not.toContain("ZU");
    expect(avatar.textContent).not.toContain("Z");
    expect(avatar.childElementCount).toBeGreaterThan(0);
    expect(within(region).getByText("Zalogowany użytkownik")).toBeVisible();
  });

  it("contrast: Anna Nowak gives letters, an unnamed session with subject zz-sub gives none", () => {
    expect(avatarOf(profile("Anna Nowak", ["rep"], "zz-sub")).textContent).toBe("AN");
    document.body.innerHTML = "";
    expect(avatarOf(profile(null, ["rep"], "zz-sub")).textContent).toBe("");
  });

  it("a name holding markup is shown as text and creates no element", () => {
    const region = profile("<b>X</b> Nowak");

    expect(within(region).getByText("<b>X</b> Nowak")).toBeVisible();
    expect(region.querySelector("b")).toBeNull();
  });
});

describe("K-05: one role line by precedence", () => {
  it.each([
    [["manager"], "Kierownik"],
    [["rep", "manager"], "Kierownik"],
    [["manager", "rep"], "Kierownik"],
    [["rep"], "Handlowiec"],
    [["administrator", "rep"], "Handlowiec"],
    [["administrator"], "Administrator"],
    [["rep", "rep"], "Handlowiec"],
  ] as [SessionInfo["roles"], string][])("%j shows %s, once", (roles, line) => {
    expect(roleLines(profile("Anna Nowak", roles))).toEqual([line]);
  });

  it("no known role shows no role line", () => {
    expect(roleLines(profile("Anna Nowak", []))).toEqual([]);
  });

  it("contrast: rep+manager shows Kierownik, rep alone shows Handlowiec", () => {
    expect(roleLines(profile("Anna Nowak", ["rep", "manager"]))).toEqual(["Kierownik"]);
    document.body.innerHTML = "";
    expect(roleLines(profile("Anna Nowak", ["rep"]))).toEqual(["Handlowiec"]);
  });

  it("the signed-in app passes the session's roles to the profile", async () => {
    stubCalendarApp({
      [`GET ${SESSION_URL}`]: {
        status: 200,
        body: { subject: "synthetic-subject-0142", name: "Anna Nowak", roles: ["rep", "manager"] },
      },
      "GET /api/reminders": { status: 200, body: { count: 0, items: [] } },
      "GET /api/calendar-link": { status: 200, body: { status: "linked" } },
    });
    window.history.replaceState(null, "", "/");
    document.body.innerHTML = '<div id="root"></div>';
    let unmount: () => void = () => undefined;
    act(() => {
      unmount = mount(document);
    });

    const region = await screen.findByRole("region", { name: "Konto" });
    expect(roleLines(region)).toEqual(["Kierownik"]);
    expect(avatarOf(region).textContent).toBe("AN");
    act(() => {
      unmount();
    });
  });
});
