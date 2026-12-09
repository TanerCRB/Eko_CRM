import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { SessionInfo } from "../../src/api/auth";
import type { Note } from "../../src/api/notes";
import { SessionContext } from "../../src/features/session/sessionContext";
import { App } from "../../src/App";
import { formatInstant } from "../../src/time/warsaw";
import { CUSTOMER_ID, FARM_RECORD, note, VISIT_ID, type RecordedCall } from "./notes-http";

// EKO-4-09: reaching one note's item in the notes list, its edit field and its card text, the way
// a user meets them. Synthetic values only (ADR-0005).

export type User = ReturnType<typeof userEvent.setup>;

export const EDIT_FIELD = /^Treść notatki/;
export const SAVE = "Zapisz notatkę";
export const CANCEL = "Anuluj";
export const VISIT_PATH = `/wizyty/${VISIT_ID}`;
export const VISIT_URL = `/api/visits/${VISIT_ID}`;
export const CUSTOMER_PATH = `/klienci/${CUSTOMER_ID}`;
export const CUSTOMER_URL = `/api/customers/${CUSTOMER_ID}`;

export function session(roles: SessionInfo["roles"] = ["rep"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

export function showApp(path: string, roles: SessionInfo["roles"] = ["rep"]) {
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
}

// A note of the caller's, told apart from the others by its own creation instant.
export function ownNote(text: string, createdAt: string, overrides: Partial<Note> = {}): Note {
  return note({ text, created_at: createdAt, ...overrides });
}

function escaped(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function notesList(): HTMLElement | null {
  return screen.queryByRole("list", { name: "Notatki" });
}

// The list item of one note, found by the actions button every item carries with the note's time.
export function queryItemOf(shown: Note): HTMLElement | null {
  const list = notesList();
  if (list === null) {
    return null;
  }
  const actionsButton = new RegExp(`zadania z notatki z ${escaped(formatInstant(shown.created_at))}$`);
  const items = Array.from(list.children).filter(
    (child): child is HTMLElement => child instanceof HTMLElement,
  );
  return items.find((item) => within(item).queryByRole("button", { name: actionsButton }) !== null) ?? null;
}

export function itemOf(shown: Note): HTMLElement {
  const item = queryItemOf(shown);
  if (item === null) {
    throw new Error(`no list item for the note created at ${shown.created_at}`);
  }
  return item;
}

export function fieldOf(shown: Note): HTMLTextAreaElement | null {
  const item = queryItemOf(shown);
  if (item === null) {
    return null;
  }
  const field = within(item).queryByRole("textbox", { name: EDIT_FIELD });
  return field instanceof HTMLTextAreaElement ? field : null;
}

export function cardTextOf(shown: Note): string | null {
  return queryItemOf(shown)?.querySelector("article .note-text")?.textContent ?? null;
}

export function editButtonOf(shown: Note): HTMLElement | null {
  const item = queryItemOf(shown);
  return item === null
    ? null
    : within(item).queryByRole("button", { name: `Edytuj notatkę z ${formatInstant(shown.created_at)}` });
}

// Opens the note's edit and replaces its text with `text`, typed as pasted so any character goes in.
export async function editText(user: User, shown: Note, text: string): Promise<HTMLTextAreaElement> {
  const button = editButtonOf(shown);
  if (button === null) {
    throw new Error(`no edit offered on the note created at ${shown.created_at}`);
  }
  await user.click(button);
  const field = fieldOf(shown);
  if (field === null) {
    throw new Error("the edit opened no field");
  }
  await user.clear(field);
  if (text !== "") {
    await user.click(field);
    await user.paste(text);
  }
  return field;
}

export async function saveEdit(user: User, shown: Note) {
  await user.click(within(itemOf(shown)).getByRole("button", { name: SAVE }));
}

export async function cancelEdit(user: User, shown: Note) {
  await user.click(within(itemOf(shown)).getByRole("button", { name: CANCEL }));
}

export async function addNote(user: User, text: string) {
  const field = screen.getByRole("textbox", { name: /^Nowa notatka/ });
  await user.click(field);
  await user.paste(text);
  await user.click(screen.getByRole("button", { name: "Dodaj notatkę" }));
}

// The GETs of `url` sent after the first call matching `method` and `after`.
export function readsAfter(
  calls: readonly RecordedCall[],
  method: string,
  after: string,
  url: string,
): number {
  const at = calls.findIndex((call) => call.method === method && call.url === after);
  if (at < 0) {
    return 0;
  }
  return calls.slice(at + 1).filter((call) => call.method === "GET" && call.url === url).length;
}

export function writes(calls: readonly RecordedCall[]): RecordedCall[] {
  return calls.filter((call) => call.method !== "GET");
}

export async function openVisitView(): Promise<User> {
  showApp(VISIT_PATH);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  await screen.findByRole("list", { name: "Notatki" });
  return userEvent.setup({ delay: null });
}

export async function openCustomerNotes(): Promise<User> {
  showApp(CUSTOMER_PATH);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  const user = userEvent.setup({ delay: null });
  await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));
  await screen.findByRole("list", { name: "Notatki" });
  return user;
}

// Lets every answer already given reach the screen.
export async function settle() {
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
}

export async function untilShown(shown: Note, text: string) {
  await vi.waitFor(() => {
    if (cardTextOf(shown) !== text) {
      throw new Error(`the note does not show "${text}" yet`);
    }
  });
}
