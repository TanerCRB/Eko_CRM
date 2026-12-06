import { useRef, useState } from "react";
import { REASSIGN_MAX_CUSTOMERS, reassignCustomers, type CustomerSummary } from "../../api/customers";
import { Button } from "../../components/Button";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { useRemindersWritten } from "../actions/remindersContext";
import { messages } from "../../i18n/pl";
import type { OwnerOption } from "./ownerOptions";

type Notice = { kind: "status" | "alert"; text: string };

interface ReassignCustomersProps {
  // The selected customers in the list's order; every one is on the list now shown.
  selected: readonly CustomerSummary[];
  // The reps offered as target; null while not read (or the read failed).
  options: readonly OwnerOption[] | null;
  onReassigned: () => void;
}

function refusalText(kind: "refused" | "rejected" | "targetRefused" | "notFound" | "failed"): string {
  switch (kind) {
    case "refused":
      return messages.customer.reassignRefused;
    case "rejected":
      return messages.customer.reassignRejected;
    case "targetRefused":
      return messages.customer.reassignTargetRefused;
    case "notFound":
      return messages.customer.reassignNotFound;
    case "failed":
      return messages.customer.reassignFailed;
  }
}

// The manager's reassignment (EKO-3-07): one request for the selected customers and one target.
// Shown to a manager only, as a convenience: the server refuses every other caller (K-01).
export function ReassignCustomers({ selected, options, onReassigned }: ReassignCustomersProps) {
  const [target, setTarget] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const inFlight = useRef(false);
  const remindersWritten = useRemindersWritten();

  const offered = options ?? [];
  const chosen = offered.find((option) => option.subject === target);
  const tooMany = selected.length > REASSIGN_MAX_CUSTOMERS;
  const ready = selected.length > 0 && !tooMany && chosen !== undefined && !pending;

  // One request at a time; a second confirm while one is on its way sends nothing.
  const reassign = async () => {
    if (inFlight.current || chosen === undefined) {
      return;
    }
    inFlight.current = true;
    setPending(true);
    setNotice(null);
    const result = await reassignCustomers({
      customer_ids: selected.map((customer) => customer.id),
      target: chosen.subject,
    });
    inFlight.current = false;
    setPending(false);
    if (result.kind === "reassigned") {
      setNotice({ kind: "status", text: messages.customer.reassigned(selected.length) });
      // Every accepted reassignment may change whose actions are due, whoever it involves (EKO-3-13).
      remindersWritten();
      onReassigned();
      return;
    }
    setNotice({ kind: "alert", text: refusalText(result.kind) });
  };

  return (
    <div className="toolbar">
      <span>{messages.customer.selectedCount(selected.length)}</span>
      <label>
        <span className="sr-only">{messages.customer.reassignTarget}</span>
        <select
          value={target}
          onChange={(event) => {
            setTarget(event.target.value);
          }}
        >
          <option value="">{messages.customer.chooseTarget}</option>
          {offered.map((option) => (
            <option key={option.subject} value={option.subject}>
              {option.label}
            </option>
          ))}
        </select>
      </label>
      <Button
        label={messages.customer.reassignOpen}
        variant="primary"
        disabled={!ready}
        aria-busy={pending}
        onClick={() => {
          setNotice(null);
          setConfirming(true);
        }}
      />
      {tooMany ? <small className="field-error">{messages.customer.reassignTooMany}</small> : null}
      {notice === null ? null : <p role={notice.kind}>{notice.text}</p>}
      {confirming && chosen !== undefined ? (
        <ConfirmDialog
          open
          title={messages.customer.reassignTitle}
          consequence={messages.customer.reassignConsequence(
            selected.map((customer) => customer.name).join(", "),
            chosen.label,
          )}
          confirmLabel={messages.customer.reassignConfirm}
          cancelLabel={messages.customer.back}
          onConfirm={() => {
            setConfirming(false);
            void reassign();
          }}
          onCancel={() => {
            setConfirming(false);
          }}
        />
      ) : null}
    </div>
  );
}
