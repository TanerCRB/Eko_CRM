import { useId, useRef, useState } from "react";
import type { editNote, NoteInput } from "../../api/notes";
import { Button } from "../../components/Button";
import { messages } from "../../i18n/pl";

type WriteResult = Awaited<ReturnType<typeof editNote>>;
type Refusal = Exclude<WriteResult, { kind: "saved" }>["kind"];

// The text of each refusal but the 422, which is shown at the field; the screen names its own.
export type RefusalTexts = Record<Exclude<Refusal, "rejected">, string>;

interface NoteFormProps {
  label: string;
  submitLabel: string;
  initialText?: string;
  refusals: RefusalTexts;
  send: (input: NoteInput) => Promise<WriteResult>;
  onSaved: () => void;
  onCancel?: () => void;
}

// P2 NoteForm: one text field sent as typed; the server trims, normalises and judges it (G-3 A,
// G-9 A). One request per submit: while one is pending a further submit, a double click
// included, is dropped (the ref holds before React renders the disabled button). The text lives in
// this form's memory only, never in the location or the browser's storage (ADR-0005-C13).
export function NoteForm({
  label,
  submitLabel,
  initialText = "",
  refusals,
  send,
  onSaved,
  onCancel,
}: NoteFormProps) {
  const [text, setText] = useState(initialText);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const inFlight = useRef(false);
  const fieldId = useId();
  const errorId = `${fieldId}-error`;

  async function submit() {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setBusy(true);
    setRefusal(null);
    const result = await send({ text });
    inFlight.current = false;
    setBusy(false);
    if (result.kind === "saved") {
      setText("");
      onSaved();
      return;
    }
    setRefusal(result.kind);
  }

  const rejected = refusal === "rejected";
  return (
    <form
      className="note-form"
      noValidate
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
            setText(event.target.value);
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
