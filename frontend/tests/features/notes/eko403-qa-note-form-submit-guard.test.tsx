import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { editNote } from "../../../src/api/notes";
import { NoteForm, type RefusalTexts } from "../../../src/features/notes/NoteForm";
import { note } from "../../support/notes-http";
import { deferred } from "../../support/visits-http";

// EKO-4-03 QA, K-07 edge "one request while the first is pending": the form has two guards, the
// `inFlight` ref and the button disabled while busy. A double click through user-event reaches the
// button only, so it is stopped by the disabled button alone, and removing the ref leaves the K-07
// double-click test green (QA mutation EKO-4-03/M-F08). A submit event reaches the form whatever
// the button's state; only the ref stops a second one while the first is pending. Synthetic values.

type WriteResult = Awaited<ReturnType<typeof editNote>>;

const REFUSALS: RefusalTexts = { notPermitted: "nie wolno", notFound: "nie ma", failed: "błąd" };

function renderForm(send: () => Promise<WriteResult>) {
  const sendSpy = vi.fn(send);
  render(
    <NoteForm
      label="Nowa notatka"
      submitLabel="Dodaj notatkę"
      refusals={REFUSALS}
      send={sendSpy}
      onSaved={() => undefined}
    />,
  );
  const field = screen.getByRole("textbox", { name: /^Nowa notatka/ });
  fireEvent.change(field, { target: { value: "Raz" } });
  const form = field.closest("form");
  if (form === null) {
    throw new Error("the field is in no form");
  }
  return { sendSpy, form };
}

describe("K-07 QA: a second submit while the first is pending sends nothing", () => {
  it("two submit events on the form before the first answer send one request", async () => {
    const pending = deferred<WriteResult>();
    const { sendSpy, form } = renderForm(() => pending.promise);

    fireEvent.submit(form);
    fireEvent.submit(form);

    expect(sendSpy).toHaveBeenCalledTimes(1);
    await act(async () => {
      pending.resolve({ kind: "saved", note: note({ text: "Raz" }) });
      await pending.promise;
    });
    expect(sendSpy).toHaveBeenCalledTimes(1);
  });

  it("contrast: a submit after the first answer sends a second request", async () => {
    const { sendSpy, form } = renderForm(() =>
      Promise.resolve<WriteResult>({ kind: "notFound" }),
    );

    fireEvent.submit(form);
    await screen.findByText("nie ma");
    fireEvent.submit(form);

    await vi.waitFor(() => {
      expect(sendSpy).toHaveBeenCalledTimes(2);
    });
  });
});
