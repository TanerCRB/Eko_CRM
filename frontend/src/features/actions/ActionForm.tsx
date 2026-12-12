import { useId, useRef, useState } from "react";
import { createAction, type ActionInput } from "../../api/actions";
import { Button } from "../../components/Button";
import { Field } from "../../components/Field";
import { useSheetLayer } from "../../components/sheetLayer";
import { messages } from "../../i18n/pl";

type CreateResult = Awaited<ReturnType<typeof createAction>>;
type Refusal = Exclude<CreateResult, { kind: "created" | "rejected" }>["kind"];
type RejectedField = Extract<CreateResult, { kind: "rejected" }>["fields"][number];

// Each refused create but a field's 422 has its own text; a 422 is shown at the field it names.
const REFUSALS: Record<Refusal | "request", string> = {
  notPermitted: messages.action.addNotPermitted,
  notFound: messages.action.noteNotFound,
  failed: messages.action.saveFailed,
  request: messages.action.requestRejected,
};

interface ActionFormProps {
  noteId: string;
  onCreated: () => void;
}

// One action per submission (G-1 A): a description and an optional due day, sent as typed; the
// server trims, normalises and judges both (K-02). The due day is the date field's own
// `YYYY-MM-DD`, never turned into an instant. One request per submit: while one is pending a
// further submit, a double click or a second submit in the same tick included, is dropped (the
// ref holds before React renders the disabled button). The text lives in this form's memory only,
// never in the location or the browser's storage (ADR-0005-C13).
export function ActionForm({ noteId, onCreated }: ActionFormProps) {
  const [description, setDescription] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | "request" | null>(null);
  const [rejected, setRejected] = useState<readonly RejectedField[]>([]);
  const inFlight = useRef(false);
  const fieldId = useId();
  const errorId = `${fieldId}-error`;
  const [layerRef, layerKeyDown] = useSheetLayer({ holdsInput: description !== "" || dueDate !== "" });

  async function submit() {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setBusy(true);
    setRefusal(null);
    setRejected([]);
    const input: ActionInput = { note_id: noteId, description };
    if (dueDate !== "") {
      input.due_date = dueDate;
    }
    const result = await createAction(input);
    inFlight.current = false;
    setBusy(false);
    if (result.kind === "created") {
      setDescription("");
      setDueDate("");
      onCreated();
      return;
    }
    if (result.kind === "rejected") {
      setRejected(result.fields);
      setRefusal(result.fields.includes("request") ? "request" : null);
      return;
    }
    setRefusal(result.kind);
  }

  const descriptionRejected = rejected.includes("description");
  return (
    <form
      className="action-form"
      noValidate
      ref={layerRef}
      onKeyDown={layerKeyDown}
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {refusal === null ? null : (
        <p role="alert" className="form-alert">
          {REFUSALS[refusal]}
        </p>
      )}
      <label className="field" htmlFor={fieldId}>
        <span>
          {messages.action.newAction}
          <span aria-hidden="true"> *</span>
          <span className="sr-only"> ({messages.required})</span>
        </span>
        <textarea
          id={fieldId}
          required
          value={description}
          readOnly={busy}
          aria-invalid={descriptionRejected ? true : undefined}
          aria-describedby={descriptionRejected ? errorId : undefined}
          onChange={(event) => {
            setDescription(event.target.value);
          }}
        />
        {descriptionRejected ? (
          <small id={errorId} className="field-error" role="alert">
            {messages.action.descriptionRejected}
          </small>
        ) : null}
      </label>
      <Field
        type="date"
        label={messages.action.dueDate}
        value={dueDate}
        readOnly={busy}
        error={rejected.includes("dueDate") ? messages.action.dueDateRejected : undefined}
        onChange={(event) => {
          setDueDate(event.target.value);
        }}
      />
      <div className="form-actions">
        <Button
          type="submit"
          variant="primary"
          label={messages.action.add}
          disabled={busy}
          aria-busy={busy}
        />
      </div>
    </form>
  );
}
