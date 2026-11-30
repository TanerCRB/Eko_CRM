import { useRef, useState } from "react";
import {
  cancelVisit,
  editVisit,
  rescheduleVisit,
  type Visit,
  type VisitChangeInput,
} from "../../api/visits";
import { Button } from "../../components/Button";
import { Field } from "../../components/Field";
import { messages } from "../../i18n/pl";
import { formatInstantTime, warsawDateOf, warsawTimeOf } from "../../time/warsaw";
import { holdsManager, holdsRep, useSession } from "../session/sessionContext";
import { offeredActions, offers, type VisitAction } from "./offers";
import { useRefusalReport } from "./RefusalScope";
import { VisitDialog } from "./VisitDialog";
import { fieldErrors, type Rejection } from "./wallTimeErrors";

type ChangeResult = Awaited<ReturnType<typeof cancelVisit>>;
type Failure = Exclude<ChangeResult, { kind: "changed" } | { kind: "rejected" }>;
type Outcome =
  | { kind: "none" }
  | { kind: "rejected"; fields: Rejection[] }
  | { kind: "message"; text: string };

// Q-5 A: the SPA cannot tell which 403 it got (the client reads no 403 body), so the caller's
// roles choose the text: holding `manager`, the likely refusal is another rep's visit (A-F01).
function failureText(result: Failure, holdsAllRecords: boolean): string {
  switch (result.kind) {
    case "refused":
      return holdsAllRecords ? messages.visit.changeNotOwn : messages.visit.changeRefused;
    case "held":
      return messages.visit.changeHeld;
    case "cancelled":
      return messages.visit.changeCancelled;
    case "restoreFirst":
      return messages.visit.changeRestoreFirst;
    case "notFound":
      return messages.visit.changeNotFound;
    case "failed":
      return messages.visit.changeFailed;
  }
}

// G-1 A: these answers say the visit differs from the screen, so the lists are read again; a 422,
// a plain failure and a 403 leave the screen as it is.
function differsFromScreen(result: Failure): boolean {
  switch (result.kind) {
    case "held":
    case "cancelled":
    case "restoreFirst":
    case "notFound":
      return true;
    case "refused":
    case "failed":
      return false;
  }
}

// How a dialog's answered change reaches the visit's actions and the screen.
interface Settle {
  done: () => void;
  differs: (text: string) => void;
  kept: () => void;
}

// One change per submit: a second submit waits for the first (the flag holds before React has
// rendered the disabled button). A success and a refusal that says the visit differs from the
// screen both read the lists again; neither sends the change again.
function useChange(settle: Settle) {
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>({ kind: "none" });
  const holdsAllRecords = holdsManager(useSession());

  async function run(send: () => Promise<ChangeResult>) {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setBusy(true);
    const result = await send();
    inFlight.current = false;
    setBusy(false);
    if (result.kind === "changed") {
      settle.done();
    } else if (result.kind === "rejected") {
      setOutcome({ kind: "rejected", fields: result.fields });
      settle.kept();
    } else {
      const text = failureText(result, holdsAllRecords);
      setOutcome({ kind: "message", text });
      if (differsFromScreen(result)) {
        settle.differs(text);
      } else {
        settle.kept();
      }
    }
  }

  return { busy, outcome, run };
}

function OutcomeAlert({ outcome }: { outcome: Outcome }) {
  if (outcome.kind === "none") {
    return null;
  }
  return (
    <p role="alert" className="form-alert">
      {outcome.kind === "rejected" ? messages.visit.changeRejected : outcome.text}
    </p>
  );
}

interface TimesFormProps {
  visit: Visit;
  withAddress: boolean;
  saveLabel: string;
  send: (input: VisitChangeInput) => Promise<ChangeResult>;
  settle: Settle;
  onClose: () => void;
}

// The new start and end as a Warsaw date and an `HH:MM` time, sent exactly as typed (ADR-0001
// Constraint 3); they start from the stored times written back by warsaw.ts. The server judges
// every value and its 422 is shown at the field it names, with the typed values kept.
function TimesForm({ visit, withAddress, saveLabel, send, settle, onClose }: TimesFormProps) {
  const [startDate, setStartDate] = useState(() => warsawDateOf(visit.starts_at));
  const [startTime, setStartTime] = useState(() => warsawTimeOf(visit.starts_at));
  const [endDate, setEndDate] = useState(() => warsawDateOf(visit.ends_at));
  const [endTime, setEndTime] = useState(() => warsawTimeOf(visit.ends_at));
  const [ownAddress, setOwnAddress] = useState(visit.own_address ?? "");
  const { busy, outcome, run } = useChange(settle);
  const errors = fieldErrors(outcome.kind === "rejected" ? outcome.fields : []);

  function submit() {
    const input: VisitChangeInput = {
      start: { date: startDate, time: startTime },
      end: { date: endDate, time: endTime },
    };
    // The edit states the whole visit: a blank own address is left out, which the server reads
    // as none (Q-3 A).
    if (withAddress && ownAddress.trim() !== "") {
      input.own_address = ownAddress;
    }
    void run(() => send(input));
  }

  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div className="dialog-body">
        <OutcomeAlert outcome={outcome} />
        <fieldset className="form-section" disabled={busy}>
          <div className="form-grid">
            <Field
              type="date"
              label={messages.visit.startDate}
              required
              value={startDate}
              error={errors.startDate}
              onChange={(event) => {
                setStartDate(event.target.value);
              }}
            />
            <Field
              type="time"
              step={60}
              label={messages.visit.startTime}
              required
              value={startTime}
              error={errors.startTime}
              onChange={(event) => {
                setStartTime(event.target.value);
              }}
            />
            <Field
              type="date"
              label={messages.visit.endDate}
              required
              value={endDate}
              error={errors.endDate}
              onChange={(event) => {
                setEndDate(event.target.value);
              }}
            />
            <Field
              type="time"
              step={60}
              label={messages.visit.endTime}
              required
              value={endTime}
              error={errors.endTime}
              onChange={(event) => {
                setEndTime(event.target.value);
              }}
            />
          </div>
          {withAddress ? (
            <Field
              label={messages.visit.ownAddress}
              placeholder={messages.visit.ownAddressHint}
              value={ownAddress}
              error={errors.ownAddress}
              onChange={(event) => {
                setOwnAddress(event.target.value);
              }}
            />
          ) : null}
        </fieldset>
      </div>
      <div className="dialog-footer">
        <Button label={messages.visit.close} onClick={onClose} />
        <Button type="submit" variant="primary" label={saveLabel} disabled={busy} aria-busy={busy} />
      </div>
    </form>
  );
}

interface DialogProps {
  visit: Visit;
  settle: Settle;
  onClose: () => void;
}

function MoveDialog({ visit, settle, onClose }: DialogProps) {
  return (
    <VisitDialog title={messages.visit.moveTitle} subtitle={visit.customer.name} onClose={onClose}>
      <TimesForm
        visit={visit}
        withAddress
        saveLabel={messages.visit.saveChange}
        send={(input) => editVisit(visit.id, input)}
        settle={settle}
        onClose={onClose}
      />
    </VisitDialog>
  );
}

// VIS-10 (G-2 A): nothing is removed; the prompt asks at once whether the visit moves to another
// time or is cancelled, and sends nothing until one is chosen.
function RemoveDialog({ visit, settle, onClose }: DialogProps) {
  const [rescheduling, setRescheduling] = useState(false);
  const { busy, outcome, run } = useChange(settle);

  if (rescheduling) {
    return (
      <VisitDialog
        title={messages.visit.rescheduleTitle}
        subtitle={visit.customer.name}
        onClose={onClose}
      >
        <TimesForm
          visit={visit}
          withAddress={false}
          saveLabel={messages.visit.rescheduleSave}
          send={({ start, end }) => rescheduleVisit(visit.id, { start, end })}
          settle={settle}
          onClose={onClose}
        />
      </VisitDialog>
    );
  }
  return (
    <VisitDialog title={messages.visit.removeTitle} subtitle={visit.customer.name} onClose={onClose}>
      <div className="dialog-body">
        <OutcomeAlert outcome={outcome} />
        <p>{messages.visit.removeQuestion}</p>
      </div>
      <div className="dialog-footer">
        <Button label={messages.visit.close} onClick={onClose} />
        <Button
          label={messages.visit.reschedule}
          disabled={busy}
          onClick={() => {
            setRescheduling(true);
          }}
        />
        <Button
          variant="danger"
          label={messages.visit.cancelVisit}
          disabled={busy}
          aria-busy={busy}
          onClick={() => {
            void run(() => cancelVisit(visit.id));
          }}
        />
      </div>
    </VisitDialog>
  );
}

// VIS-13: a Held visit that did not take place becomes Cancelled through the same cancel.
function DidNotHappenDialog({ visit, settle, onClose }: DialogProps) {
  const { busy, outcome, run } = useChange(settle);
  return (
    <VisitDialog
      title={messages.visit.didNotHappenTitle}
      subtitle={visit.customer.name}
      onClose={onClose}
    >
      <div className="dialog-body">
        <OutcomeAlert outcome={outcome} />
        <p>{messages.visit.didNotHappenQuestion}</p>
      </div>
      <div className="dialog-footer">
        <Button label={messages.visit.close} onClick={onClose} />
        <Button
          variant="danger"
          label={messages.visit.confirm}
          disabled={busy}
          aria-busy={busy}
          onClick={() => {
            void run(() => cancelVisit(visit.id));
          }}
        />
      </div>
    </VisitDialog>
  );
}

interface VisitActionsProps {
  visit: Visit;
  // Called once a change succeeds or is refused because the visit differs from the screen, so the
  // screen reads its visits again.
  onChanged: () => void;
}

const LABELS: Record<VisitAction, string> = {
  move: messages.visit.move,
  remove: messages.visit.remove,
  didNotHappen: messages.visit.didNotHappen,
};

// What a visit offers comes from its server state (offers.ts). Offered by role only (Q-5 A): a
// caller without `rep` sees no action; the server still decides every change (ADR-0003-C44). An
// open dialog is shown only while the listed visit still offers its action (G-2 A): after a
// refusal and the re-read it closes, and its refusal text is shown by the RefusalScope instead.
export function VisitActions({ visit, onChanged }: VisitActionsProps) {
  const [open, setOpen] = useState<VisitAction | null>(null);
  const session = useSession();
  const report = useRefusalReport();
  const offered = offeredActions(visit);
  if (!holdsRep(session) || offered.length === 0) {
    return null;
  }
  const shown = open !== null && offers(visit, open) ? open : null;
  const close = () => {
    report(visit.id, null);
    setOpen(null);
  };
  const settleOf = (action: VisitAction): Settle => ({
    done: () => {
      report(visit.id, null);
      setOpen(null);
      onChanged();
    },
    differs: (text) => {
      report(visit.id, { action, text });
      onChanged();
    },
    kept: () => {
      report(visit.id, null);
    },
  });
  const time = messages.visit.timeRange(
    formatInstantTime(visit.starts_at),
    formatInstantTime(visit.ends_at),
  );
  const named = (action: string) => messages.visit.actionOn(action, visit.customer.name, time);

  return (
    <div className="visit-actions">
      {offered.map((action) => (
        <Button
          key={action}
          variant={action === "move" ? "secondary" : "ghost"}
          label={LABELS[action]}
          aria-label={named(LABELS[action])}
          onClick={() => {
            setOpen(action);
          }}
        />
      ))}
      {shown === "move" ? (
        <MoveDialog visit={visit} settle={settleOf("move")} onClose={close} />
      ) : null}
      {shown === "remove" ? (
        <RemoveDialog visit={visit} settle={settleOf("remove")} onClose={close} />
      ) : null}
      {shown === "didNotHappen" ? (
        <DidNotHappenDialog visit={visit} settle={settleOf("didNotHappen")} onClose={close} />
      ) : null}
    </div>
  );
}
