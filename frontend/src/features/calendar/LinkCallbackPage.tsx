import { useEffect, useState } from "react";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { holdsRep, useSession } from "../session/sessionContext";
import type { LinkCallback } from "./callback";
import { useLinkStatus } from "./linkStatusContext";
import { CALENDAR_PATH } from "./paths";
import { useLinkStart } from "./useLinkStart";

type Outcome =
  | { kind: "completing" }
  | { kind: "linked" }
  | { kind: "refused" | "tryLater" | "unavailable" }
  | { kind: "notReturned"; errorDescription: string | null };

function firstOutcome(callback: LinkCallback | null, rep: boolean): Outcome {
  if (callback?.kind === "notReturned") {
    return callback;
  }
  return callback !== null && rep ? { kind: "completing" } : { kind: "notReturned", errorDescription: null };
}

// The provider's redirect lands here (ADR-0006 *Binding*, step 3). The address bar was already
// replaced at page start (`takeLinkCallback`), so the completion leaves with no value in any URL.
// A session without `rep` sends nothing. Every outcome but success offers a fresh start.
export function LinkCallbackPage({ callback }: { callback: LinkCallback | null }) {
  const rep = holdsRep(useSession());
  const status = useLinkStatus();
  const changed = status?.changed;
  const [outcome, setOutcome] = useState<Outcome>(() => firstOutcome(callback, rep));
  const { state: starting, start } = useLinkStart();

  useEffect(() => {
    if (callback?.kind !== "returned" || !rep) {
      return;
    }
    let current = true;
    void callback.complete().then((result) => {
      if (!current) {
        return;
      }
      setOutcome(result);
      if (result.kind === "linked") {
        changed?.();
      }
    });
    return () => {
      current = false;
    };
  }, [callback, rep, changed]);

  if (!rep) {
    return <p>{messages.calendarLink.repsOnly}</p>;
  }
  if (outcome.kind === "completing") {
    return <p role="status">{messages.calendarLink.completing}</p>;
  }
  if (outcome.kind === "linked") {
    return (
      <>
        <p role="status">{messages.calendarLink.completed}</p>
        <a
          className="button button-secondary"
          href={CALENDAR_PATH}
          onClick={(event) => {
            followLink(event, CALENDAR_PATH);
          }}
        >
          {messages.calendarLink.toScreen}
        </a>
      </>
    );
  }
  return (
    <div className="form-alert">
      {outcome.kind === "notReturned" ? (
        <>
          <p>{messages.calendarLink.notCompleted}</p>
          <p>{messages.calendarLink.notCompletedExplanation}</p>
          {outcome.errorDescription === null || outcome.errorDescription === "" ? null : (
            <p>{messages.calendarLink.providerSaid(outcome.errorDescription)}</p>
          )}
        </>
      ) : (
        <p>{messages.calendarLink.startFailed[outcome.kind]}</p>
      )}
      {starting.kind === "failed" ? (
        <p role="alert">{messages.calendarLink.startFailed[starting.reason]}</p>
      ) : null}
      <button
        type="button"
        className="button button-primary"
        disabled={starting.kind === "starting"}
        aria-busy={starting.kind === "starting"}
        onClick={start}
      >
        {messages.calendarLink.retry}
      </button>
    </div>
  );
}
