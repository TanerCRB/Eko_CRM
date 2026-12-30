import { useId, useRef, useState } from "react";
import type { editNote, NoteInput } from "../../api/notes";
import { Button } from "../../components/Button";
import { useSheetLayer } from "../../components/sheetLayer";
import { messages } from "../../i18n/pl";
import { useUnsavedText } from "../../routing/unsaved";

type WriteResult = Awaited<ReturnType<typeof editNote>>;
type Refusal = Exclude<WriteResult, { kind: "saved" }>["kind"];

// The text of each refusal but the 422, which is shown at the field; the screen names its own.
export type RefusalTexts = Record<Exclude<Refusal, "rejected">, string>;

// What the form holds between renders: the typed text, whether its submit is pending, its refusal.
export interface NoteDraft {
  text: string;
  busy: boolean;
  refusal: Refusal | null;
}

export type DraftUpdate = (change: (draft: NoteDraft) => NoteDraft) => void;

interface NoteFormProps {
  label: string;
  submitLabel: string;
  initialText?: string;
  refusals: RefusalTexts;
  send: (input: NoteInput) => Promise<WriteResult>;
  onSaved: () => void;
  onCancel?: () => void;
  // Held by the screen instead of the form, so the draft outlives the form's unmount (EKO-4-09).
  held?: { draft: NoteDraft; update: DraftUpdate };
}

// P2 NoteForm: one text field sent as typed; the server trims, normalises and judges it (G-3 A,
// G-9 A). One request per submit: while one is pending a further submit, a double click
// included, is dropped (the ref holds before React renders the disabled button). The text lives in
// this form's memory only, or the screen's when `held` gives it one, never in the location or the
// browser's storage (ADR-0005-C13).
export function NoteForm({
  label,
  submitLabel,
  initialText = "",
  refusals,
  send,
  onSaved,
  onCancel,
  held,
}: NoteFormProps) {
  const [own, setOwn] = useState<NoteDraft>(() => ({
    text: initialText,
    busy: false,
    refusal: null,
  }));
  const { text, busy, refusal } = held?.draft ?? own;
  // A held draft may outlive this form, so the screen holding it says whether it is unsaved.
  useUnsavedText(held === undefined && text !== initialText);
  const update: DraftUpdate = held?.update ?? setOwn;
  const inFlight = useRef(false);
  const fieldId = useId();
  const errorId = `${fieldId}-error`;
  const [layerRef, layerKeyDown] = useSheetLayer({ cancel: onCancel, holdsInput: text !== "" });

  async function submit() {
    // `busy` stops a submit from a form mounted again while a held draft's request is pending.
    if (inFlight.current || busy) {
      return;
    }
    inFlight.current = true;
    update((draft) => ({ ...draft, busy: true, refusal: null }));
    const result = await send({ text });
    inFlight.current = false;
    if (result.kind === "saved") {
      update((draft) => ({ ...draft, text: "", busy: false }));
      onSaved();
      return;
    }
    update((draft) => ({ ...draft, busy: false, refusal: result.kind }));
  }

  const rejected = refusal === "rejected";
  return (
    <form
      className="note-form"
      noValidate
      ref={layerRef}
      onKeyDown={layerKeyDown}
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {refusal === null || rejected ? null : (
        <p role="alert" className="form-alert">
          {refusals[refusal]}
        </p>
      )}
      <label className="field" htmlFor={fieldId}>
        <span>
          {label}
          <span aria-hidden="true"> *</span>
          <span className="sr-only"> ({messages.required})</span>
        </span>
        <textarea
          id={fieldId}
          required
          value={text}
          readOnly={busy}
          aria-invalid={rejected ? true : undefined}
          aria-describedby={rejected ? errorId : undefined}
          onChange={(event) => {
            const typed = event.target.value;
            update((draft) => ({ ...draft, text: typed }));
          }}
        />
        {rejected ? (
          <small id={errorId} className="field-error" role="alert">
            {messages.note.textRejected}
          </small>
        ) : null}
      </label>
      <div className="form-actions">
        {onCancel === undefined ? null : <Button label={messages.note.cancel} onClick={onCancel} />}
        <Button type="submit" variant="primary" label={submitLabel} disabled={busy} aria-busy={busy} />
      </div>
    </form>
  );
}
