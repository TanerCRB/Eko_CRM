import { useEffect, useRef, useState } from "react";
import { countryName, POLAND } from "../../api/countries";
import {
  archiveCustomer,
  readCustomer,
  restoreCustomer,
  type CustomerRecord,
  type LikelyDuplicate,
  type ReadResult,
} from "../../api/customers";
import { Button } from "../../components/Button";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { CustomerSheet, type SheetDetail } from "../../components/CustomerSheet";
import { SideSheet } from "../../components/SideSheet";
import { messages } from "../../i18n/pl";
import { waiveNextLeave } from "../../routing/unsaved";
import { CustomerNotes } from "../notes/CustomerNotes";
import type { CustomerDraft } from "./CustomerForm";
import { DuplicateWarning } from "./DuplicateWarning";
import { draftOf, EditCustomer } from "./EditCustomer";

type DetailState = { kind: "loading" } | ReadResult;

type Change = "archive" | "restore";

// What the last action on this screen came to: a success is a status, a failure an alert.
type Notice = { kind: "status" | "alert"; text: string };

interface CustomerDetailProps {
  id: string;
  // The create answer for this id, so the screen after saving shows the server's record without a
  // second request; null means read it.
  created: CustomerRecord | null;
  // That create answer's warning (EKO-3-09 G-10 A); null when it carried none.
  createdDuplicates: LikelyDuplicate[] | null;
  // Closes the sheet: the close button, or Escape with no inner layer open.
  onClose: () => void;
  // Closes the sheet on the browser's close request that is not an Escape (EKO-3-14 D-2).
  onCloseRequest: () => void;
  // A successful edit, archive or restore, so the list behind is read again (EKO-3-14 C-6). Called
  // even when the answer arrives after the sheet closed (C-7).
  onChanged: () => void;
}

// The stored address and tax ID as the server returned them; voivodeship and county exist only
// for Poland, and the tax ID is named a NIP there.
function addressDetails(customer: CustomerRecord): SheetDetail[] {
  const shown = (value: string | null | undefined) => value ?? messages.customer.notGiven;
  const polish = customer.country === POLAND;
  const details: SheetDetail[] = [
    { label: messages.customer.street, value: shown(customer.street) },
    { label: messages.customer.postalCode, value: shown(customer.postal_code) },
    { label: messages.customer.town, value: shown(customer.town) },
  ];
  if (polish) {
    details.push(
      { label: messages.customer.voivodeship, value: shown(customer.voivodeship) },
      { label: messages.customer.county, value: shown(customer.county) },
    );
  }
  details.push({
    label: polish ? messages.customer.nip : messages.customer.foreignTaxId,
    value: shown(customer.tax_id),
  });
  return details;
}

// The customer's record in the side sheet over the list (EKO-3-14). Mounted with `key={id}`, so
// another customer starts from a fresh state.
export function CustomerDetail({
  id,
  created,
  createdDuplicates,
  onClose,
  onCloseRequest,
  onChanged,
}: CustomerDetailProps) {
  const [state, setState] = useState<DetailState>(() =>
    created === null ? { kind: "loading" } : { kind: "found", customer: created },
  );
  const needsRead = created === null;
  // The values the edit form started from, held while it is open; null when it is not.
  const [editing, setEditing] = useState<CustomerDraft | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  // The last save's warning, in page memory only: a reload or another customer loses it.
  const [duplicates, setDuplicates] = useState<LikelyDuplicate[] | null>(createdDuplicates);
  const [confirmingArchive, setConfirmingArchive] = useState(false);
  const [pending, setPending] = useState<Change | null>(null);
  const changeInFlight = useRef(false);
  // A confirmed archive cancelled the customer's open actions on the server (EKO-4-06), so the
  // action lists already shown read them again; a restore reopens none, so it leaves them.
  const [actionsRevision, setActionsRevision] = useState(0);

  useEffect(() => {
    if (!needsRead) {
      return;
    }
    let current = true;
    void readCustomer(id).then((result) => {
      if (current) {
        setState(result);
      }
    });
    return () => {
      current = false;
    };
  }, [id, needsRead]);

  // One archive or restore at a time; the state shown is the one the server answered.
  const change = async (which: Change) => {
    if (changeInFlight.current) {
      return;
    }
    changeInFlight.current = true;
    setNotice(null);
    setPending(which);
    const result = await (which === "archive" ? archiveCustomer(id) : restoreCustomer(id));
    changeInFlight.current = false;
    setPending(null);
    if (result.kind === "changed" && result.customer.archived === (which === "archive")) {
      onChanged();
      setState({ kind: "found", customer: result.customer });
      if (which === "archive") {
        setActionsRevision((last) => last + 1);
      }
      const text =
        which === "archive" ? messages.customer.archivedNotice : messages.customer.restoredNotice;
      setNotice({ kind: "status", text });
      return;
    }
    const text =
      which === "archive" ? messages.customer.archiveFailed : messages.customer.restoreFailed;
    setNotice({ kind: "alert", text });
  };

  const draft = state.kind === "found" ? draftOf(state.customer) : null;

  // Escape closes only the innermost layer: the open edit form acts as its "Anuluj" (C-7); the
  // archive confirmation handles its own Escape before it reaches the sheet.
  const escape = () => {
    if (editing !== null) {
      setEditing(null);
      return;
    }
    onClose();
  };

  // A close request closes the same inner layer first, unless the browser closes the dialog anyway.
  const closeRequest = (forced: boolean) => {
    if (editing !== null && !forced) {
      setEditing(null);
      return;
    }
    if (forced) {
      // The dialog is already closed, so there is no sheet to stay in (EKO-3-14 D-2).
      waiveNextLeave();
    }
    onCloseRequest();
  };

  return (
    <SideSheet
      label={state.kind === "found" ? state.customer.name : messages.customer.sheetTitle}
      closeLabel={messages.customer.closeSheet}
      onClose={(forced) => {
        if (forced) {
          waiveNextLeave();
        }
        onClose();
      }}
      onEscape={escape}
      onCloseRequest={closeRequest}
    >
      {state.kind === "found" && editing !== null ? (
        <EditCustomer
          customer={state.customer}
          draft={editing}
          onSaved={(customer, likelyDuplicates) => {
            onChanged();
            setState({ kind: "found", customer });
            setDuplicates(likelyDuplicates);
            setEditing(null);
            setNotice({ kind: "status", text: messages.customer.saved });
          }}
          onRestored={(customer) => {
            onChanged();
            setState({ kind: "found", customer });
          }}
          onCancel={() => {
            setEditing(null);
          }}
        />
      ) : state.kind === "found" ? (
        <>
          <CustomerSheet
            customer={state.customer}
            countryLabel={countryName(state.customer.country)}
            details={addressDetails(state.customer)}
            status={state.customer.archived ? messages.customer.archived : messages.customer.active}
          />
          {notice === null ? null : <p role={notice.kind}>{notice.text}</p>}
          {duplicates === null ? null : <DuplicateWarning entries={duplicates} />}
          <div className="form-actions">
            {draft === null ? null : (
              <Button
                label={messages.customer.edit}
                disabled={pending !== null}
                onClick={() => {
                  setNotice(null);
                  setEditing(draft);
                }}
              />
            )}
            {state.customer.archived ? (
              <Button
                label={messages.customer.restore}
                variant="primary"
                disabled={pending !== null}
                aria-busy={pending === "restore"}
                onClick={() => {
                  void change("restore");
                }}
              />
            ) : (
              <Button
                label={messages.customer.archive}
                variant="danger"
                disabled={pending !== null}
                aria-busy={pending === "archive"}
                onClick={() => {
                  setNotice(null);
                  setConfirmingArchive(true);
                }}
              />
            )}
          </div>
          {confirmingArchive ? (
            <ConfirmDialog
              open
              title={messages.customer.archiveTitle}
              consequence={messages.customer.archiveConsequence}
              confirmLabel={messages.customer.archive}
              cancelLabel={messages.customer.back}
              onConfirm={() => {
                setConfirmingArchive(false);
                void change("archive");
              }}
              onCancel={() => {
                setConfirmingArchive(false);
              }}
            />
          ) : null}
        </>
      ) : null}
      {/* Outside the branches above, so opening the edit form keeps typed note text (EKO-4-13). */}
      {state.kind === "found" ? (
        <CustomerNotes
          customerId={state.customer.id}
          actionsRevision={actionsRevision}
          hidden={editing !== null}
        />
      ) : null}
      {state.kind === "loading" ? <p role="status">{messages.loading}</p> : null}
      {state.kind === "notFound" ? <p role="alert">{messages.customer.notFound}</p> : null}
      {state.kind === "failed" ? <p role="alert">{messages.customer.readFailed}</p> : null}
    </SideSheet>
  );
}
