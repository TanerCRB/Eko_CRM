import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../../../src/App";
import type { SessionInfo } from "../../../src/api/auth";
import { pageNavigation } from "../../../src/api/navigation";
import type { Note } from "../../../src/api/notes";
import { SessionContext } from "../../../src/features/session/sessionContext";
import {
  note,
  noteList,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  FARM_RECORD,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-3-14 fix round 1 (QA), D-3: the note forms became layers of the customer side sheet, where
// Escape in a note edit form acts as its "Anuluj". The same NoteForm also serves a visit's notes,
// outside any sheet, where Escape did nothing before this task and must still do nothing (nothing
// beyond today). The sheet tests prove only the inside; this is the outside half. Its contrast is
// eko314-fix-r02's "in a note edit form, Escape acts as its 'Anuluj'": the same form and key,
// inside the sheet.
inDeviceZone();

const EDIT = /^Edytuj notatkę/;
const NOTE_TEXT = /^Treść notatki/;

beforeAll(async () => {
  await import("../../../src/features/Wizyty");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("D-3 (QA): outside a side sheet, Escape in a note edit form changes nothing", () => {
  it("on a visit's notes, Escape keeps the edit form open with the typed text", async () => {
    const own: Note = note({ text: "Pierwotna treść" });
    stubNoteApi({
      [`GET /api/visits/${VISIT_ID}`]: { status: 200, body: visitOn("planned") },
      [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList(own),
    });
    const session: SessionInfo = { subject: "synthetic-subject-0001", name: "Anna Testowa", roles: ["rep"] };
    window.history.replaceState(null, "", `/wizyty/${VISIT_ID}`);
    render(
      <SessionContext value={session}>
        <App />
      </SessionContext>,
    );
    await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name });
    const user = userEvent.setup({ delay: null });
    await user.click(await screen.findByRole("button", { name: EDIT }));
    const field = screen.getByRole("textbox", { name: NOTE_TEXT });
    await user.type(field, " Dopisane.");

    await user.keyboard("{Escape}");

    expect(screen.getByRole("textbox", { name: NOTE_TEXT })).toHaveValue("Pierwotna treść Dopisane.");
    expect(window.location.pathname).toBe(`/wizyty/${VISIT_ID}`);
  });
});
