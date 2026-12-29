import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import type { Visit } from "../../api/visits";
import { useDecisions } from "./decisionContext";
import { messages } from "../../i18n/pl";
import { offers, type VisitAction } from "./offers";
import { ChangeDialog, type Settle } from "./VisitActions";
import { VisitChangesContext, type VisitChanges, type VisitControl } from "./visitChanges";

interface OpenChange {
  visitId: string;
  action: VisitAction;
  onChanged: () => void;
}

interface Refusal {
  visitId: string;
  action: VisitAction;
  text: string;
}

function keyOf(visitId: string, action: VisitControl): string {
  return `${visitId}:${action}`;
}

// Why an open dialog went away before its change was answered: the visit as it is listed now.
function closedText(listed: Visit | undefined): string {
  switch (listed?.state) {
    case "held":
      return messages.visit.changeHeld;
    case "cancelled":
      return messages.visit.changeCancelled;
    default:
      return messages.visit.changeOvertaken;
  }
}

interface RefusalScopeProps {
  // The visits the screen lists right now, `null` while it lists none (loading or failed).
  visits: readonly Visit[] | null;
  // A lasting element of this list that can hold focus (`tabIndex={-1}`), for when the action
  // button that held it is gone.
  landing: RefObject<HTMLElement | null>;
  children: ReactNode;
}

// G-2 A: the open change dialog is held here, above the rows, so a re-read that moves its visit
// (My day's next-visit card and agenda) keeps the dialog and its typed values while the listed visit
// still offers the action (G-2a). Once it does not (Held, Cancelled, gone, or the re-read failed),
// the dialog closes for good and its refusal text is shown here instead, until the next answered
// change or closed dialog in this list. Screen state only.
export function RefusalScope({ visits, landing, children }: RefusalScopeProps) {
  const [open, setOpen] = useState<OpenChange | null>(null);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const openers = useRef(new Map<string, HTMLElement>());
  const alertRef = useRef<HTMLParagraphElement>(null);
  // The control that was detached while it held focus.
  const detached = useRef<string | null>(null);
  const dialogShown = useRef(false);
  const decisions = useDecisions();

  const listed = open === null ? undefined : visits?.find((visit) => visit.id === open.visitId);
  const shown = open !== null && listed !== undefined && offers(listed, open.action) ? listed : null;
  if (open !== null && shown === null) {
    // A dialog hidden once stays closed: a later re-read never brings it back empty. One closed
    // before any refusal (EKO-4-14: its visit ended meanwhile) says why, since what was typed is gone.
    setOpen(null);
    if (refusal?.visitId !== open.visitId || refusal.action !== open.action) {
      setRefusal({ visitId: open.visitId, action: open.action, text: closedText(listed) });
    }
  }
  useEffect(() => {
    dialogShown.current = shown !== null;
  });
  const inDialog =
    refusal !== null &&
    open !== null &&
    shown !== null &&
    open.visitId === refusal.visitId &&
    open.action === refusal.action;

  const changes: VisitChanges = {
    open: (visitId, action, onChanged) => {
      setOpen({ visitId, action, onChanged });
    },
    opener: (visitId, action) => (element) => {
      if (element === null) {
        return;
      }
      const key = keyOf(visitId, action);
      openers.current.set(key, element);
      return () => {
        if (document.activeElement === element) {
          detached.current = key;
        }
        if (openers.current.get(key) === element) {
          openers.current.delete(key);
        }
      };
    },
  };
  // EKO-4-14 (#302): a re-read that takes the focused control away (its visit moved, was cancelled
  // or ended) hands focus to the same control where the visit is listed now, else to the list's
  // landing element. A control still in place, or focus the user has moved, is left alone.
  useEffect(() => {
    const key = detached.current;
    detached.current = null;
    if (key !== null && document.activeElement === document.body) {
      (openers.current.get(key) ?? landing.current)?.focus();
    }
  });

  const close = () => {
    setRefusal(null);
    setOpen(null);
  };
  // A change answered here may have taken a visit out of Awaiting decision, so the shell's prompt
  // reads again too (R-02 of EKO-5-04).
  const settleOf = ({ visitId, action, onChanged }: OpenChange): Settle => ({
    done: () => {
      setRefusal(null);
      setOpen(null);
      onChanged();
      decisions?.reread();
    },
    differs: (text) => {
      setRefusal({ visitId, action, text });
      onChanged();
      decisions?.reread();
    },
    // The dialog shows this outcome itself; one closed meanwhile leaves its text standing.
    kept: () => {
      if (dialogShown.current) {
        setRefusal(null);
      }
    },
  });

  return (
    <VisitChangesContext value={changes}>
      {refusal === null || inDialog ? null : (
        <p ref={alertRef} role="alert" className="form-alert" tabIndex={-1}>
          {refusal.text}
        </p>
      )}
      {children}
      {open === null || shown === null ? null : (
        <ChangeDialog
          key={keyOf(open.visitId, open.action)}
          visit={shown}
          action={open.action}
          settle={settleOf(open)}
          onClose={close}
          // A dialog the re-read closed hands focus to its refusal text; one the user closed, to the
          // button that opens it where the visit is listed now, or to the landing element.
          focusAfter={() =>
            alertRef.current ??
            openers.current.get(keyOf(open.visitId, open.action)) ??
            landing.current
          }
        />
      )}
    </VisitChangesContext>
  );
}
