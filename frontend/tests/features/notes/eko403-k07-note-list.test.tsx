import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  CUSTOMER_ID,
  customerNotesUrl,
  FARM_RECORD,
  note,
  noteList,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
  type RecordedCall,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-03 K-07, the lists: the visit view lists that visit's notes and the customer view its visit
// and customer-level notes, each with its author (or the fixed fallback), its creation time from
// warsaw.ts, the manager mark from `by_manager`, and an edit control only where the answer says
// `authored_by_caller`. Text is shown as text; the order is the server's. Device in New York,
// every answer stubbed, synthetic values only (ADR-0005).
inDeviceZone();

const FALLBACK_AUTHOR = "Nieznany autor";
const MANAGER_MARK = "Kierownik";
const EDIT = /^Edytuj notatkę/;

function session(roles: SessionInfo["roles"], name = "Anna Testowa"): SessionInfo {
  return { subject: "synthetic-subject-0001", name, roles };
}

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
  await import("../../../src/features/Klienci");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function visitRoutes(notes: NoteReply, state: "planned" | "held" | "cancelled" = "planned") {
  return {
    [`GET /api/visits/${VISIT_ID}`]: { status: 200 as const, body: visitOn(state) },
    [`GET ${visitNotesUrl(VISIT_ID)}`]: notes,
  };
}

function show(path: string, roles: SessionInfo["roles"], name?: string) {
  window.history.replaceState(null, "", path);
  render(
    <SessionContext value={session(roles, name)}>
      <App />
    </SessionContext>,
  );
}

async function openVisit(notes: NoteReply, roles: SessionInfo["roles"] = ["rep"], name?: string) {
  const stub = stubNoteApi(visitRoutes(notes));
  show(`/wizyty/${VISIT_ID}`, roles, name);
  await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
  return stub;
}

async function cards(): Promise<HTMLElement[]> {
  const list = await screen.findByRole("list", { name: "Notatki" });
  return within(list).getAllByRole("article");
}

function requested(calls: readonly RecordedCall[]): string[] {
  return calls.map((call) => `${call.method} ${call.url}`);
}

describe("K-07: the visit view lists that visit's notes with author and Warsaw time", () => {
  it("each note shows its author, its Warsaw creation time and its text", async () => {
    const first = note({ text: "Ustalono dostawę nawozu.", created_at: "2026-11-20T09:15:00Z" });
    const second = note({
      text: "Klient prosi o cennik.",
      created_at: "2026-11-19T15:05:00Z",
      author_name: "Jan Przykładowy",
      authored_by_caller: false,
    });
    const { calls } = await openVisit(noteList(first, second));

    const [newer, older] = await cards();
    expect(newer).toHaveTextContent("Anna Testowa");
    expect(newer).toHaveTextContent("20 listopada 2026, 10:15");
    expect(newer).toHaveTextContent("Ustalono dostawę nawozu.");
    expect(older).toHaveTextContent("Jan Przykładowy");
    expect(older).toHaveTextContent("19 listopada 2026, 16:05");
    // The visit view reads only that visit's notes, never the customer's.
    expect(requested(calls)).toEqual([
      `GET /api/visits/${VISIT_ID}`,
      `GET ${visitNotesUrl(VISIT_ID)}`,
    ]);
  });

  it("an instant late on 31 December UTC shows 1 January in Warsaw, not the device's 31 December", async () => {
    await openVisit(noteList(note({ created_at: "2026-12-31T23:30:00Z" })));

    const [card] = await cards();
    expect(card).toHaveTextContent("1 stycznia 2027, 00:30");
    expect(card).not.toHaveTextContent("31 grudnia");
  });

  it.each([
    ["the spring change", "2026-03-29T01:30:00Z", "29 marca 2026, 03:30"],
    ["the autumn change", "2026-10-25T01:30:00Z", "25 października 2026, 02:30"],
  ])("a time on the day of %s shows the Warsaw hour", async (_, instant, shown) => {
    await openVisit(noteList(note({ created_at: instant })));
    const [card] = await cards();
    expect(card).toHaveTextContent(shown);
  });

  it("notes are listed in the server's order, newest first, and never reordered", async () => {
    const newest = note({ text: "trzecia", created_at: "2026-11-22T08:00:00Z" });
    const middle = note({ text: "druga", created_at: "2026-11-21T08:00:00Z" });
    const oldest = note({ text: "pierwsza", created_at: "2026-11-20T08:00:00Z" });
    await openVisit(noteList(newest, middle, oldest));

    expect((await cards()).map((card) => card.querySelector("p.note-text")?.textContent)).toEqual([
      "trzecia",
      "druga",
      "pierwsza",
    ]);
  });

  it("contrast: an edited note the server keeps in place stays there, out of time order", async () => {
    const edited = note({ text: "starsza, w miejscu", created_at: "2026-11-20T08:00:00Z" });
    const later = note({ text: "nowsza", created_at: "2026-11-21T08:00:00Z" });
    await openVisit(noteList(edited, later));

    expect((await cards()).map((card) => card.querySelector("p.note-text")?.textContent)).toEqual([
      "starsza, w miejscu",
      "nowsza",
    ]);
  });

  it("an empty list shows an empty state, not an error", async () => {
    await openVisit(noteList());

    expect(await screen.findByText("Nie ma jeszcze notatek")).toBeVisible();
    expect(screen.queryByRole("list", { name: "Notatki" })).not.toBeInTheDocument();
    expect(screen.queryByText("Nie udało się wczytać notatek.")).not.toBeInTheDocument();
  });

  it("contrast: a failed read is said as such, never shown as an empty list", async () => {
    await openVisit({ status: 500, body: { detail: "error" } });

    expect(await screen.findByText("Nie udało się wczytać notatek.")).toBeVisible();
    expect(screen.queryByText("Nie ma jeszcze notatek")).not.toBeInTheDocument();
  });
});

describe("K-07: the manager mark and the author fallback", () => {
  it("a marked note shows the manager mark; contrast: the same note unmarked shows none", async () => {
    const marked = note({ by_manager: true, author_name: "Maria Kierownik" });
    const unmarked: Note = { ...marked, id: note().id, by_manager: false };
    await openVisit(noteList(marked, unmarked));

    const [withMark, withoutMark] = await cards();
    expect(within(withMark as HTMLElement).getByText(MANAGER_MARK)).toBeVisible();
    expect(within(withoutMark as HTMLElement).queryByText(MANAGER_MARK)).not.toBeInTheDocument();
  });

  it("an author with no name shows the fixed fallback, never `null` or blank", async () => {
    await openVisit(noteList(note({ author_name: null })));

    const [card] = await cards();
    const author = within(card as HTMLElement).getByText(FALLBACK_AUTHOR);
    expect(author).toBeVisible();
    expect(card).not.toHaveTextContent("null");
  });

  it("contrast: a named author shows the name, not the fallback", async () => {
    await openVisit(noteList(note({ author_name: "Jan Przykładowy" })));

    const [card] = await cards();
    expect(card).toHaveTextContent("Jan Przykładowy");
    expect(card).not.toHaveTextContent(FALLBACK_AUTHOR);
  });
});

describe("K-07: the edit control follows `authored_by_caller` only", () => {
  it("a note the caller authored offers an edit; contrast: the same note not authored offers none", async () => {
    const own = note({ text: "moja" });
    const notOwn: Note = { ...own, id: note().id, text: "nie moja", authored_by_caller: false };
    await openVisit(noteList(own, notOwn));

    const [ownCard, otherCard] = await cards();
    expect(within(ownCard as HTMLElement).getByRole("button", { name: EDIT })).toBeVisible();
    expect(within(otherCard as HTMLElement).queryByRole("button", { name: EDIT })).toBeNull();
  });

  it("a session holding `manager`, named as the author, gets no edit on a note not marked its own", async () => {
    const notOwn = note({
      by_manager: true,
      author_name: "Maria Kierownik",
      authored_by_caller: false,
    });
    await openVisit(noteList(notOwn), ["rep", "manager"], "Maria Kierownik");

    const [card] = await cards();
    expect(within(card as HTMLElement).queryByRole("button", { name: EDIT })).toBeNull();
  });

  it("contrast: a session without `rep` gets the edit on a note marked its own", async () => {
    const own = note({ by_manager: true, author_name: "Inna Osoba", authored_by_caller: true });
    await openVisit(noteList(own), ["manager"], "Maria Kierownik");

    const [card] = await cards();
    expect(within(card as HTMLElement).getByRole("button", { name: EDIT })).toBeVisible();
  });
});

describe("K-07: note text is shown as text", () => {
  it("markup in a note is shown literally and creates no element", async () => {
    const markup = '<img src=x onerror="alert(1)"><b>pogrubione</b>';
    await openVisit(noteList(note({ text: markup })));

    const [card] = await cards();
    expect(card).toHaveTextContent(markup);
    expect(document.querySelector("img[src='x']")).toBeNull();
    expect(card?.querySelector("b")).toBeNull();
  });

  it("line breaks and repeated spaces inside a note are kept in its text", async () => {
    const text = "Pierwsza linia\nDruga  linia\tz tabulatorem";
    await openVisit(noteList(note({ text })));

    const [card] = await cards();
    expect(card?.querySelector("p.note-text")?.textContent).toBe(text);
  });
});

describe("K-07: the customer view lists visit notes and customer-level notes", () => {
  async function openCustomer(notes: NoteReply) {
    const stub = stubNoteApi({
      [`GET /api/customers/${CUSTOMER_ID}`]: { status: 200, body: FARM_RECORD },
      [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: notes,
    });
    show(`/klienci/${CUSTOMER_ID}`, ["rep"]);
    await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
    return stub;
  }

  it("both kinds are listed, each visit note tied to its visit by the identifier alone", async () => {
    const onVisit = note({ text: "z wizyty" });
    const onCustomer = note({
      text: "o kliencie",
      visit_id: null,
      by_manager: true,
      author_name: "Maria Kierownik",
      authored_by_caller: false,
    });
    const { calls } = await openCustomer(noteList(onVisit, onCustomer));
    const user = userEvent.setup({ delay: null });

    await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));

    const [visitCard, customerCard] = await cards();
    expect(visitCard).toHaveTextContent("z wizyty");
    expect(visitCard).toHaveTextContent("Notatka z wizyty");
    expect(customerCard).toHaveTextContent("o kliencie");
    expect(customerCard).toHaveTextContent("Notatka o kliencie");
    expect(within(customerCard as HTMLElement).getByText(MANAGER_MARK)).toBeVisible();
    // No visit is read to show a visit note: the identifier is all the note carries (Q-F A).
    expect(requested(calls)).toEqual([
      // EKO-3-14: the list behind the sheet.
      "GET /api/customers",
      `GET /api/customers/${CUSTOMER_ID}`,
      `GET ${customerNotesUrl(CUSTOMER_ID)}`,
    ]);
  });

  it("an empty customer list shows the empty state", async () => {
    await openCustomer(noteList());
    const user = userEvent.setup({ delay: null });

    await user.click(screen.getByRole("button", { name: "Pokaż notatki" }));

    expect(await screen.findByText("Nie ma jeszcze notatek")).toBeVisible();
  });
});
