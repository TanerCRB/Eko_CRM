import { useEffect, useId, useRef, useState } from "react";
import { decideCancel, decideReschedule, type Visit } from "../../api/visits";
import { Button } from "../../components/Button";
import { messages } from "../../i18n/pl";
import { formatInstant } from "../../time/warsaw";
import { holdsManager, useSession } from "../session/sessionContext";
import { customerLabel } from "./customerLabel";
import { type Decisions, useDecisions } from "./decisionContext";
import { failureText, type Settle, TimesForm } from "./VisitActions";
import { VisitDialog } from "./VisitDialog";

function focusMain() {
  document.getElementById("main")?.focus();
}

interface Outcome {
  visitId: string;
  text: string;
}

// The shell's decision prompt (EKO-5-04, VIS-11): one Awaiting-decision visit of the caller's own
// at a time, named by its customer and its Europe/Warsaw start (gate 1 G-4 A), both as text. The
// reschedule takes the EKO-4-02 time entry; the cancel for good is sent only once confirmed in a
// dialog, as the VIS-10 cancel is (gate-2 amendment under K-03). Each choice sends one decision per
// click, and every answer asks the prompt read again, so a visit decided elsewhere leaves the prompt.
function Prompt({ decisions }: { decisions: Decisions }) {
  const titleId = useId();
  const titleRef = useRef<HTMLElement>(null);
  const holdsAllRecords = holdsManager(useSession());
  const [rescheduling, setRescheduling] = useState<Visit | null>(null);
  const [confirming, setConfirming] = useState<Visit | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const inFlight = useRef(false);
  const [busy, setBusy] = useState(false);
  // The visit a choice made in the prompt took away, so focus follows to the next prompt or to the
  // page once it is gone; an effect still pending from an earlier render must not take it.
  const leaving = useRef<string | null>(null);
  const visit = decisions.next;
  const visitId = visit?.id;
  // A refusal is shown with its own visit, or alone once no visit is left to prompt.
  const shown = outcome !== null && (visit === null || visit.id === outcome.visitId) ? outcome : null;

  useEffect(() => {
    if (leaving.current === null || leaving.current === visitId) {
      return;
    }
    leaving.current = null;
    if (titleRef.current === null) {
      focusMain();
    } else {
      titleRef.current.focus();
    }
  }, [visitId]);

  async function cancelForGood(target: Visit) {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setBusy(true);
    setOutcome(null);
    const result = await decideCancel(target.id);
    inFlight.current = false;
    setBusy(false);
    setConfirming(null);
    if (result.kind === "changed") {
      leaving.current = target.id;
      decisions.decided(target.id);
      return;
    }
    // The cancel has no body, so a 422 is a failure like any other.
    const text =
      result.kind === "rejected" ? messages.visit.changeFailed : failureText(result, holdsAllRecords);
    setOutcome({ visitId: target.id, text });
    decisions.reread();
  }

  const settle = (target: Visit): Settle => ({
    done: () => {
      setRescheduling(null);
      decisions.decided(target.id);
    },
    differs: decisions.reread,
    kept: decisions.reread,
  });

  return (
    <>
      {visit === null ? (
        shown === null ? null : (
          <div className="sync-notice decision-notice">
            <p role="alert">{shown.text}</p>
            <Button
              label={messages.visit.close}
              onClick={() => {
                setOutcome(null);
                focusMain();
              }}
            />
          </div>
        )
      ) : (
        <section className="sync-notice decision-notice" aria-labelledby={titleId}>
          <p>
            <strong id={titleId} ref={titleRef} tabIndex={-1}>
              {messages.visit.decisionTitle}
            </strong>
            {messages.visit.decisionBody}
          </p>
          <p className="decision-visit">
            <span className="decision-customer">{customerLabel(visit)}</span>{" "}
            <time dateTime={visit.starts_at}>{formatInstant(visit.starts_at)}</time>
          </p>
          {shown === null ? null : <p role="alert">{shown.text}</p>}
          <div className="decision-choices">
            <Button
              variant="primary"
              label={messages.visit.reschedule}
              disabled={busy}
              onClick={() => {
                setOutcome(null);
                setRescheduling(visit);
              }}
            />
            <Button
              variant="danger"
              label={messages.visit.decisionCancel}
              disabled={busy}
              aria-busy={busy}
              onClick={() => {
                setOutcome(null);
                setConfirming(visit);
              }}
            />
            <Button
              variant="ghost"
              label={messages.visit.decisionPostpone}
              disabled={busy}
              onClick={() => {
                leaving.current = visit.id;
                setOutcome(null);
                decisions.postpone(visit.id);
              }}
            />
          </div>
        </section>
      )}
      {confirming === null ? null : (
        <VisitDialog
          title={messages.visit.decisionCancelTitle}
          subtitle={customerLabel(confirming)}
          // The opener may be gone with its visit; the next prompt or the page takes focus.
          focusAfter={() => titleRef.current ?? document.getElementById("main")}
          onClose={() => {
            setConfirming(null);
          }}
        >
          <div className="dialog-body">
            <p>{messages.visit.decisionCancelQuestion}</p>
          </div>
          <div className="dialog-footer">
            <Button
              label={messages.visit.close}
              onClick={() => {
                setConfirming(null);
              }}
            />
            <Button
              variant="danger"
              label={messages.visit.cancelVisit}
              disabled={busy}
              aria-busy={busy}
              onClick={() => {
                void cancelForGood(confirming);
              }}
            />
          </div>
        </VisitDialog>
      )}
      {rescheduling === null ? null : (
        <VisitDialog
          title={messages.visit.rescheduleTitle}
          subtitle={customerLabel(rescheduling)}
          // The opener may be gone with its visit; the next prompt or the page takes focus.
          focusAfter={() => titleRef.current ?? document.getElementById("main")}
          onClose={() => {
            setRescheduling(null);
          }}
        >
          <TimesForm
            visit={rescheduling}
            withAddress={false}
            saveLabel={messages.visit.rescheduleSave}
            send={({ start, end }) => decideReschedule(rescheduling.id, { start, end })}
            settle={settle(rescheduling)}
            onClose={() => {
              setRescheduling(null);
            }}
          />
        </VisitDialog>
      )}
    </>
  );
}

// Nothing for a session the prompt read is never asked for (K-05).
export function DecisionPrompt() {
  const decisions = useDecisions();
  return decisions === null ? null : <Prompt decisions={decisions} />;
}
