import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { Action } from "../../../src/api/actions";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  action,
  ACTIONS_URL,
  actionList,
  NOT_FOUND,
  NOT_PERMITTED,
  note,
  NOTE_ID,
  noteActionsUrl,
  rejectedAt,
  sequence,
  stubActionApi,
  VISIT_ID,
  visit,
  writes,
  type ActionReply,
  type ReplySource,
} from "../../support/actions-http";
import { deferred } from "../../support/visits-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-04 K-06, the note view: each note lists the actions created from it and, on a note the
// caller wrote, offers a one-action form; one submission sends one request, a double click
// included; each refusal shows its own message, a 422 at its field; the description reaches
// neither the location nor the browser's storage. Device in New York, every answer stubbed,
// synthetic values only (ADR-0005).
inDeviceZone();

const SHOW = /^Pokaż zadania z notatki/;
const DESCRIPTION = /^Nowe zadanie/;
const DUE = /^Termin/;
const ADD = "Dodaj zadanie";
const ADDED = "Zadanie dodane.";
const MESSAGES = {
  descriptionRejected: "Wpisz opis zadania, najwyżej 1000 znaków.",
  dueDateRejected: "Podaj poprawną datę terminu.",
  addNotPermitted: "Zadanie z tej notatki może dodać tylko jej autor.",
  noteNotFound: "Nie znaleziono tej notatki wśród notatek, które możesz czytać.",
  saveFailed: "Nie udało się zapisać zadania. Spróbuj ponownie.",
};

const VISIT_PATH = `/wizyty/${VISIT_ID}`;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function session(roles: SessionInfo["roles"]): SessionInfo {
  return { subject: "synthetic-subject-0001", name: "Anna Testowa", roles };
}

async function openNote(
  routes: Record<string, ReplySource>,
  shownNote: Note = note(),
  roles: SessionInfo["roles"] = ["rep"],
) {
  const stub = stubActionApi({
    [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visit() },
    [`GET /api/visits/${VISIT_ID}/notes`]: { status: 200, body: { items: [shownNote] } },
    [`GET ${noteActionsUrl(NOTE_ID)}`]: actionList(),
    ...routes,
  });
  window.history.replaceState(null, "", VISIT_PATH);
  render(
    <SessionContext value={session(roles)}>
      <App />
    </SessionContext>,
  );
  const user = userEvent.setup({ delay: null });
  await user.click(await screen.findByRole("button", { name: SHOW }));
  return { ...stub, user };
}

function descriptionField() {
  return screen.getByRole("textbox", { name: DESCRIPTION });
}

function shownDescriptions(): (string | null)[] {
  const list = screen.getByRole("list", { name: "Zadania z notatki" });
  return within(list)
    .getAllByRole("article")
    .map((card) => card.querySelector("h3")?.textContent ?? null);
}

function refusalTexts(): string[] {
  return Object.values(MESSAGES).filter((text) => screen.queryByText(text) !== null);
}

describe("K-06: the note view lists that note's actions", () => {
  it("the actions are read from the note's own path only once asked for, in the server's order", async () => {
    const first = action({ description: "Zadzwonić do klienta" });
    const second = action({ description: "Wysłać ofertę" });
    const stub = stubActionApi({
      [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visit() },
      [`GET /api/visits/${VISIT_ID}/notes`]: { status: 200, body: { items: [note()] } },
      [`GET ${noteActionsUrl(NOTE_ID)}`]: actionList(first, second),
    });
    window.history.replaceState(null, "", VISIT_PATH);
    render(
      <SessionContext value={session(["rep"])}>
        <App />
      </SessionContext>,
    );
    const user = userEvent.setup({ delay: null });
    const toggle = await screen.findByRole("button", { name: SHOW });

    expect(stub.calls.map((call) => call.url)).not.toContain(noteActionsUrl(NOTE_ID));
    await user.click(toggle);

    await screen.findByRole("list", { name: "Zadania z notatki" });
    expect(shownDescriptions()).toEqual(["Zadzwonić do klienta", "Wysłać ofertę"]);
    expect(stub.calls.filter((call) => call.url === noteActionsUrl(NOTE_ID))).toHaveLength(1);
  });

  it("a note with no action shows an empty state, not a blank", async () => {
    await openNote({});

    expect(await screen.findByText("Brak zadań z tej notatki")).toBeVisible();
  });

  it("a failed read is shown as a failure, not as an empty list", async () => {
    await openNote({ [`GET ${noteActionsUrl(NOTE_ID)}`]: { status: 500, body: { detail: "x" } } });

    expect(await screen.findByText("Nie udało się wczytać zadań.")).toBeVisible();
    expect(screen.queryByText("Brak zadań z tej notatki")).not.toBeInTheDocument();
  });

  it("the form is offered on a note the caller wrote", async () => {
    await openNote({});

    expect(await screen.findByRole("textbox", { name: DESCRIPTION })).toBeVisible();
    expect(screen.getByLabelText(DUE)).toBeVisible();
    expect(screen.getByRole("button", { name: ADD })).toBeEnabled();
  });

  it("contrast: no form on a note the answer says the caller did not write", async () => {
    await openNote({}, note({ authored_by_caller: false, author_name: "Inny Autor" }));

    await screen.findByText("Brak zadań z tej notatki");
    expect(screen.queryByRole("textbox", { name: DESCRIPTION })).toBeNull();
    expect(screen.queryByRole("button", { name: ADD })).toBeNull();
  });
});

describe("K-06: one submission sends one action", () => {
  it("the description and the due day are posted once with the note, then the list is read again", async () => {
    const created = action({ description: "Przywieźć próbki", due_date: "2026-12-01" });
    const { calls, user } = await openNote({
      [`GET ${noteActionsUrl(NOTE_ID)}`]: sequence(actionList(), actionList(created)),
      [`POST ${ACTIONS_URL}`]: { status: 201, body: created },
    });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Przywieźć próbki");
    await user.type(screen.getByLabelText(DUE), "2026-12-01");
    await user.click(screen.getByRole("button", { name: ADD }));

    expect(await screen.findByText(ADDED)).toBeVisible();
    expect(writes(calls)).toEqual([
      {
        method: "POST",
        url: ACTIONS_URL,
        body: { note_id: NOTE_ID, description: "Przywieźć próbki", due_date: "2026-12-01" },
      },
    ]);
    await screen.findByRole("list", { name: "Zadania z notatki" });
    expect(shownDescriptions()).toEqual(["Przywieźć próbki"]);
    expect(descriptionField()).toHaveValue("");
  });

  it("a create with no due day sends no due day", async () => {
    const { calls, user } = await openNote({
      [`POST ${ACTIONS_URL}`]: { status: 201, body: action() },
    });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Bez daty");
    await user.click(screen.getByRole("button", { name: ADD }));

    await screen.findByText(ADDED);
    expect(writes(calls)).toEqual([
      { method: "POST", url: ACTIONS_URL, body: { note_id: NOTE_ID, description: "Bez daty" } },
    ]);
  });

  it("a double click, and a further click, send one request while the first is pending", async () => {
    const pending = deferred<ActionReply>();
    const { calls, user } = await openNote({ [`POST ${ACTIONS_URL}`]: () => pending.promise });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Raz");
    const add = screen.getByRole("button", { name: ADD });
    await user.dblClick(add);
    await user.click(add);

    expect(writes(calls)).toHaveLength(1);
    pending.resolve({ status: 201, body: action({ description: "Raz" }) });
    expect(await screen.findByText(ADDED)).toBeVisible();
    expect(writes(calls)).toHaveLength(1);
  });

  it("two submits in one tick send one request", async () => {
    const pending = deferred<ActionReply>();
    const { calls, user } = await openNote({ [`POST ${ACTIONS_URL}`]: () => pending.promise });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Raz");
    const form = descriptionField().closest("form");
    if (form === null) {
      throw new Error("the description field is in no form");
    }
    form.requestSubmit();
    form.requestSubmit();

    await vi.waitFor(() => {
      expect(writes(calls)).toHaveLength(1);
    });
    pending.resolve({ status: 201, body: action({ description: "Raz" }) });
    await screen.findByText(ADDED);
    expect(writes(calls)).toHaveLength(1);
  });

  it("contrast: once the first create is answered, a second submit sends a second request", async () => {
    const { calls, user } = await openNote({
      [`POST ${ACTIONS_URL}`]: { status: 201, body: action({ description: "Dwa" }) },
    });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Dwa");
    await user.click(screen.getByRole("button", { name: ADD }));
    await screen.findByText(ADDED);
    await user.type(descriptionField(), "Dwa");
    await user.click(screen.getByRole("button", { name: ADD }));

    await vi.waitFor(() => {
      expect(writes(calls)).toHaveLength(2);
    });
  });
});

describe("K-06: each refused create shows its own message", () => {
  it.each([
    ["403 not permitted", NOT_PERMITTED, MESSAGES.addNotPermitted],
    ["404 not found", NOT_FOUND, MESSAGES.noteNotFound],
    ["500", { status: 500 as const, body: { detail: "error" } }, MESSAGES.saveFailed],
    ["422 at the description", rejectedAt("description"), MESSAGES.descriptionRejected],
    ["422 at the due day", rejectedAt("due_date"), MESSAGES.dueDateRejected],
  ])("a create answered %s shows its own message, no other, and keeps the text", async (_, reply, text) => {
    const { user } = await openNote({ [`POST ${ACTIONS_URL}`]: reply });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Zostaje w polu");
    await user.click(screen.getByRole("button", { name: ADD }));

    expect(await screen.findByText(text)).toBeVisible();
    expect(refusalTexts()).toEqual([text]);
    expect(descriptionField()).toHaveValue("Zostaje w polu");
    expect(screen.queryByText(ADDED)).not.toBeInTheDocument();
  });

  it("a 422 at the description is shown at the description field", async () => {
    const { user } = await openNote({ [`POST ${ACTIONS_URL}`]: rejectedAt("description") });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), " ");
    await user.click(screen.getByRole("button", { name: ADD }));

    await screen.findByText(MESSAGES.descriptionRejected);
    expect(descriptionField()).toHaveAttribute("aria-invalid", "true");
    expect(descriptionField()).toHaveAccessibleDescription(MESSAGES.descriptionRejected);
    expect(screen.getByLabelText(DUE)).not.toHaveAttribute("aria-invalid");
  });

  it("a 422 at the due day is shown at the due-day field", async () => {
    const { user } = await openNote({ [`POST ${ACTIONS_URL}`]: rejectedAt("due_date") });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), "Opis");
    await user.type(screen.getByLabelText(DUE), "2026-12-01");
    await user.click(screen.getByRole("button", { name: ADD }));

    await screen.findByText(MESSAGES.dueDateRejected);
    expect(screen.getByLabelText(DUE)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByLabelText(DUE)).toHaveAccessibleDescription(MESSAGES.dueDateRejected);
    expect(descriptionField()).not.toHaveAttribute("aria-invalid");
  });
});

describe("K-06: the description reaches neither the location nor the browser's storage", () => {
  it("after a create and the re-read list, no URL, history state or storage holds it", async () => {
    const text = "Poufny opis zadania 4815";
    const created: Action = action({ description: text, owner_name: "Anna Znacznik" });
    const { user } = await openNote({
      [`GET ${noteActionsUrl(NOTE_ID)}`]: sequence(actionList(), actionList(created)),
      [`POST ${ACTIONS_URL}`]: { status: 201, body: created },
    });

    await user.type(await screen.findByRole("textbox", { name: DESCRIPTION }), text);
    await user.click(screen.getByRole("button", { name: ADD }));
    await screen.findByRole("heading", { level: 3, name: text });

    const stored = [window.localStorage, window.sessionStorage].flatMap((storage) =>
      Array.from({ length: storage.length }, (_, index) => {
        const key = storage.key(index) ?? "";
        return `${key}=${storage.getItem(key) ?? ""}`;
      }),
    );
    const places = [
      window.location.href,
      decodeURIComponent(window.location.href),
      JSON.stringify(window.history.state),
      ...stored,
    ];
    for (const place of places) {
      expect(place).not.toContain("Poufny");
      expect(place).not.toContain("Znacznik");
    }
    expect(window.location.pathname).toBe(VISIT_PATH);
  });
});
