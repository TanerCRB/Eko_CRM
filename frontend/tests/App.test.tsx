import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/App";

describe("App (walking skeleton shell, P2 look)", () => {
  it("shows the placeholder workspace heading as the page's main heading", () => {
    render(<App />);
    expect(screen.getByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
  });

  it("names the product inside the labelled main navigation", () => {
    render(<App />);
    const nav = screen.getByRole("navigation", { name: "Nawigacja główna" });
    expect(within(nav).getByText("Eko CRM")).toBeInTheDocument();
  });

  // EKO-1-42 (C-2 A): the sidebar offers every destination, not only "/".
  it("offers every destination in order, with the dashboard marked as the current page", () => {
    render(<App />);
    const nav = screen.getByRole("navigation", { name: "Nawigacja główna" });
    const links = within(nav).getAllByRole("link");
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["Pulpit", "/"],
      ["Mój dzień", "/moj-dzien"],
      ["Klienci", "/klienci"],
      ["Wizyty", "/wizyty"],
      ["Zadania", "/zadania"],
    ]);
    expect(links[0]).toHaveAccessibleName("Pulpit");
    expect(links[0]).toHaveAttribute("aria-current", "page");
    expect(within(nav).getAllByRole("link", { current: "page" })).toEqual([links[0]]);
  });

  it("lets keyboard users skip to the main content", () => {
    render(<App />);
    const skip = screen.getByRole("link", { name: "Przejdź do treści" });
    const main = screen.getByRole("main");
    expect(skip).toHaveAttribute("href", `#${main.id}`);
    expect(main).toHaveAttribute("tabindex", "-1");
  });

  it("opens and closes the navigation from the header's menu button", async () => {
    const user = userEvent.setup();
    render(<App />);
    const button = screen.getByRole("button", { name: "Otwórz lub zamknij nawigację" });
    const nav = screen.getByRole("navigation", { name: "Nawigacja główna" });
    expect(button).toHaveAttribute("aria-controls", nav.id);
    expect(button).toHaveAttribute("aria-expanded", "false");
    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "false");
  });

  // EKO-1-42 G-6 A (C-2 A): the welcome panel and its copy are gone; the heading and intro stay.
  it("shows no welcome panel, and keeps the dashboard heading and intro", () => {
    render(<App />);
    expect(screen.queryByRole("region", { name: "Eko CRM działa" })).toBeNull();
    expect(screen.queryByText(/nie zawiera jeszcze danych klientów/)).toBeNull();
    expect(within(screen.getByRole("main")).queryAllByRole("link")).toEqual([]);
    expect(screen.getByRole("heading", { level: 1, name: "Pulpit" })).toBeVisible();
    expect(screen.getByText("Pierwsze funkcje pojawią się w kolejnych wydaniach.")).toBeVisible();
  });
});
