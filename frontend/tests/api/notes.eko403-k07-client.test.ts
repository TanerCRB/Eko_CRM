import { afterEach, describe, expect, it, vi } from "vitest";
import {
  addCustomerNote,
  addVisitNote,
  editNote,
  listCustomerNotes,
  listVisitNotes,
  type Note,
} from "../../src/api/notes";
import {
  CUSTOMER_ID,
  customerNotesUrl,
  note,
  NOT_FOUND,
  NOT_PERMITTED,
  noteList,
  noteUrl,
  OTHER_VISIT_ID,
  stubNoteApi,
  TEXT_REJECTED,
  VISIT_ID,
  visitNotesUrl,
} from "../support/notes-http";
import { inDeviceZone } from "../support/zone";

// EKO-4-03 K-07, the typed client half: the five note operations go to their own paths with the
// text as the whole body, answers are read through the contract and an item outside it fails the
// whole read, a visit's list holds only that visit's notes and a customer's only that customer's,
// and each refusal of a write comes back as its own kind. Synthetic values only (ADR-0005).
inDeviceZone();

afterEach(() => {
  vi.unstubAllGlobals();
});

const OWN = note({ text: "Własna notatka" });
const BY_MANAGER = note({
  visit_id: null,
  by_manager: true,
  author_name: "Maria Kierownik",
  authored_by_caller: false,
});

describe("K-07: the note lists are read through the contract", () => {
  it("a visit's notes are read in the server's order, every field kept", async () => {
    const newer = note({ created_at: "2026-11-21T08:00:00Z" });
    const older = note({ created_at: "2026-11-19T08:00:00Z", author_name: null });
    stubNoteApi({ [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList(newer, older) });

    expect(await listVisitNotes(VISIT_ID)).toEqual({ kind: "listed", notes: [newer, older] });
  });

  it("a customer's notes hold its visit notes and its customer-level notes", async () => {
    stubNoteApi({ [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: noteList(OWN, BY_MANAGER) });

    expect(await listCustomerNotes(CUSTOMER_ID)).toEqual({
      kind: "listed",
      notes: [OWN, BY_MANAGER],
    });
  });

  it("an empty list is a list, not a failure", async () => {
    stubNoteApi({ [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList() });
    expect(await listVisitNotes(VISIT_ID)).toEqual({ kind: "listed", notes: [] });
  });

  it("contrast: a visit list holding another visit's note fails closed", async () => {
    stubNoteApi({
      [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList(OWN, note({ visit_id: OTHER_VISIT_ID })),
    });
    expect(await listVisitNotes(VISIT_ID)).toEqual({ kind: "failed" });
  });

  it("contrast: a visit list holding a customer-level note fails closed", async () => {
    stubNoteApi({ [`GET ${visitNotesUrl(VISIT_ID)}`]: noteList(OWN, BY_MANAGER) });
    expect(await listVisitNotes(VISIT_ID)).toEqual({ kind: "failed" });
  });

  it("contrast: a customer list holding another customer's note fails closed", async () => {
    const foreign = note({ customer_id: "5e1f2c3b-4d5e-4f6a-9b7c-8d9e0f1a2b3c" });
    stubNoteApi({ [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: noteList(OWN, foreign) });
    expect(await listCustomerNotes(CUSTOMER_ID)).toEqual({ kind: "failed" });
  });

  it.each([
    ["no `authored_by_caller`", { authored_by_caller: undefined }],
    ["`authored_by_caller` as text", { authored_by_caller: "true" }],
    ["`by_manager` as null", { by_manager: null }],
    ["`by_manager` missing", { by_manager: undefined }],
    ["`author_name` as a number", { author_name: 7 }],
    ["`created_at` with no offset", { created_at: "2026-11-20T09:15:00" }],
    ["`created_at` not a time", { created_at: "jutro" }],
    ["`text` as null", { text: null }],
    ["an `id` that is not a UUID", { id: "note-1" }],
    ["a `visit_id` that is not a UUID", { visit_id: "visit-1" }],
  ])("an item with %s makes the list a failure", async (_, broken) => {
    const item = { ...OWN, ...broken };
    stubNoteApi({
      [`GET ${visitNotesUrl(VISIT_ID)}`]: { status: 200, raw: JSON.stringify({ items: [item] }) },
    });
    expect(await listVisitNotes(VISIT_ID)).toEqual({ kind: "failed" });
  });

  it("a list read refused as not found is told apart from a failed read", async () => {
    stubNoteApi({
      [`GET ${visitNotesUrl(VISIT_ID)}`]: NOT_FOUND,
      [`GET ${customerNotesUrl(CUSTOMER_ID)}`]: { status: 500, body: { detail: "error" } },
    });
    expect(await listVisitNotes(VISIT_ID)).toEqual({ kind: "notFound" });
    expect(await listCustomerNotes(CUSTOMER_ID)).toEqual({ kind: "failed" });
  });

  it("an identifier that is not a UUID sends nothing", async () => {
    const { calls } = stubNoteApi({});
    expect(await listVisitNotes("../customers")).toEqual({ kind: "notFound" });
    expect(await listCustomerNotes("abc")).toEqual({ kind: "notFound" });
    expect(await editNote("abc", { text: "x" })).toEqual({ kind: "notFound" });
    expect(calls).toEqual([]);
  });
});

describe("K-07: the writes send the text only, and each refusal is its own kind", () => {
  it("a visit note is posted to the visit's notes with the text as the whole body", async () => {
    const saved: Note = note({ text: "Nowa" });
    const { calls } = stubNoteApi({
      [`POST ${visitNotesUrl(VISIT_ID)}`]: { status: 201, body: saved },
    });

    expect(await addVisitNote(VISIT_ID, { text: "Nowa" })).toEqual({ kind: "saved", note: saved });
    expect(calls).toEqual([{ method: "POST", url: visitNotesUrl(VISIT_ID), body: { text: "Nowa" } }]);
  });

  it("a customer note is posted to the customer's notes", async () => {
    const saved: Note = note({ visit_id: null, text: "O kliencie" });
    const { calls } = stubNoteApi({
      [`POST ${customerNotesUrl(CUSTOMER_ID)}`]: { status: 201, body: saved },
    });

    expect(await addCustomerNote(CUSTOMER_ID, { text: "O kliencie" })).toEqual({
      kind: "saved",
      note: saved,
    });
    expect(calls).toEqual([
      { method: "POST", url: customerNotesUrl(CUSTOMER_ID), body: { text: "O kliencie" } },
    ]);
  });

  it("an edit puts the text to the note's own path", async () => {
    const saved: Note = { ...OWN, text: "Poprawiona" };
    const { calls } = stubNoteApi({ [`PUT ${noteUrl(OWN.id)}`]: { status: 200, body: saved } });

    expect(await editNote(OWN.id, { text: "Poprawiona" })).toEqual({ kind: "saved", note: saved });
    expect(calls).toEqual([{ method: "PUT", url: noteUrl(OWN.id), body: { text: "Poprawiona" } }]);
  });

  it.each([
    ["403 not permitted", NOT_PERMITTED, "notPermitted"],
    ["404 not found", NOT_FOUND, "notFound"],
    ["422 for the text", TEXT_REJECTED, "rejected"],
    ["500", { status: 500 as const, body: { detail: "error" } }, "failed"],
    ["503", { status: 503 as const, body: { detail: "temporarily unavailable" } }, "failed"],
  ])("an edit answered %s comes back as its own kind", async (_, reply, kind) => {
    stubNoteApi({ [`PUT ${noteUrl(OWN.id)}`]: reply });
    expect(await editNote(OWN.id, { text: "x" })).toEqual({ kind });
  });

  it.each([
    ["403", NOT_PERMITTED, "notPermitted"],
    ["404", NOT_FOUND, "notFound"],
    ["422", TEXT_REJECTED, "rejected"],
  ])("an add answered %s comes back as its own kind", async (_, reply, kind) => {
    stubNoteApi({
      [`POST ${visitNotesUrl(VISIT_ID)}`]: reply,
      [`POST ${customerNotesUrl(CUSTOMER_ID)}`]: reply,
    });
    expect(await addVisitNote(VISIT_ID, { text: "x" })).toEqual({ kind });
    expect(await addCustomerNote(CUSTOMER_ID, { text: "x" })).toEqual({ kind });
  });

  it("a saved answer outside the contract is a failure, not a saved note", async () => {
    stubNoteApi({
      [`PUT ${noteUrl(OWN.id)}`]: {
        status: 200,
        raw: JSON.stringify({ ...OWN, authored_by_caller: "yes" }),
      },
    });
    expect(await editNote(OWN.id, { text: "x" })).toEqual({ kind: "failed" });
  });
});
