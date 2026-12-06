import { useRef, useState } from "react";
import { unlink } from "../../api/calendarLink";
import { messages } from "../../i18n/pl";
import { useLinkStatus } from "./linkStatusContext";
import { useLinkStart } from "./useLinkStart";

type UnlinkState =
  | { kind: "idle" }
  | { kind: "unlinking" }
  | { kind: "unlinked"; access: "withdrawn" | "pending" | "remove_by_hand" }
  | { kind: "failed" };

// The caller's own link (ACC-2; ADR-0006 *Who links*): its status, a link or relink, and an
// unlink with the outcome the server reports. A failed status read is a load error here, never
// "not linked". A session without `rep` gets no link UI and sends nothing (C-3 A).
export function CalendarLinkScreen() {
  const status = useLinkStatus();
  const { state: starting, start } = useLinkStart();
  const [unlinking, setUnlinking] = useState<UnlinkState>({ kind: "idle" });
  const inFlight = useRef(false);

  const unlinkOwn = () => {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setUnlinking({ kind: "unlinking" });
    void unlink().then((result) => {
      inFlight.current = false;
      setUnlinking(result);
      // A failed answer does not mean nothing changed: the server may already read "not linked".
      status?.changed();
    });
  };

  if (status === null) {
    return <p>{messages.calendarLink.repsOnly}</p>;
  }
  const { state } = status;
  return (
    <section className="calendar-link" aria-label={messages.calendarLink.statusLabel}>
      <p>{messages.calendarLink.intro}</p>
      {state.kind === "loading" ? <p role="status">{messages.loading}</p> : null}
      {state.kind === "failed" ? (
        <div role="alert" className="form-alert">
          <p>{messages.calendarLink.statusFailed}</p>
          <button type="button" className="button button-secondary" onClick={status.changed}>
            {messages.calendarLink.retry}
          </button>
        </div>
      ) : null}
      {state.kind === "read" ? (
        <>
          <p className="calendar-link-status">{messages.calendarLink.status[state.status]}</p>
          <div className="form-actions">
            <button
              type="button"
              className="button button-primary"
              disabled={starting.kind === "starting"}
              aria-busy={starting.kind === "starting"}
              onClick={start}
            >
              {state.status === "not_linked"
                ? messages.calendarLink.link
                : messages.calendarLink.relink}
            </button>
            {state.status !== "not_linked" ? (
              <button
                type="button"
                className="button button-secondary"
                disabled={unlinking.kind === "unlinking"}
                aria-busy={unlinking.kind === "unlinking"}
                onClick={unlinkOwn}
              >
                {messages.calendarLink.unlink}
              </button>
            ) : null}
          </div>
        </>
      ) : null}
      {starting.kind === "failed" ? (
        <p role="alert" className="form-alert">
          {messages.calendarLink.startFailed[starting.reason]}
        </p>
      ) : null}
      {unlinking.kind === "unlinked" ? (
        <p role="status">{messages.calendarLink.unlinked[unlinking.access]}</p>
      ) : null}
      {unlinking.kind === "failed" ? (
        <p role="alert" className="form-alert">
          {messages.calendarLink.unlinkFailed}
        </p>
      ) : null}
    </section>
  );
}
