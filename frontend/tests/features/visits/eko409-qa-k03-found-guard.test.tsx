import { screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import { ownNote, settle, showApp, VISIT_PATH, VISIT_URL } from "../../support/note-edits";
import {
  FARM_RECORD,
  noteList,
  stubNoteApi,
  VISIT_ID,
  visitNotesUrl,
  visitOn,
  type NoteReply,
} from "../../support/notes-http";
import { inDeviceZone } from "../../support/zone";

// EKO-4-09 K-03, QA contrast for the `found` condition in VisitView: the notes section stays
// mounted on a failed re-read only of a visit that was once found. A visit whose very first read
// fails was never shown, so its notes are neither read nor shown (the EKO-4-03 rule "the notes are
// read only once the visit itself was read"). The one changed element between the two tests is
// the first visit answer. Device in New York, every answer stubbed, synthetic values only
// (ADR-0005).
inDeviceZone();

const NOTES = visitNotesUrl(VISIT_ID);
const READ_FAILED = "Nie udało się wczytać wizyty.";
const SERVER_ERROR: NoteReply = { status: 500, body: { detail: "internal error" } };
const noteA = ownNote("Rozmowa o nawozach na wiosnę.", "2026-11-20T09:15:00Z");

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

function open(firstVisitAnswer: NoteReply) {
  const stub = stubNoteApi({
    [`GET ${VISIT_URL}`]: firstVisitAnswer,
    [`GET ${NOTES}`]: noteList(noteA),
  });
  showApp(VISIT_PATH);
  return stub;
}

describe("K-03 (QA): the notes stay only for a visit once found", () => {
  it("a first visit read failing with 500 shows the failure and neither reads nor shows the notes", async () => {
    const { calls } = open(SERVER_ERROR);

    expect(await screen.findByText(READ_FAILED)).toBeVisible();
    await settle();

    expect(screen.queryByRole("heading", { level: 2, name: "Notatki" })).toBeNull();
    expect(calls.filter((call) => call.url === NOTES)).toEqual([]);
  });

  it("contrast: a first visit read answering the visit shows the notes, read once", async () => {
    const { calls } = open({ status: 200, body: visitOn("planned") });

    expect(await screen.findByRole("heading", { level: 1, name: FARM_RECORD.name })).toBeVisible();
    expect(await screen.findByRole("list", { name: "Notatki" })).toBeVisible();
    await settle();

    expect(screen.getByRole("heading", { level: 2, name: "Notatki" })).toBeVisible();
    expect(calls.filter((call) => call.url === NOTES)).toHaveLength(1);
  });
});
