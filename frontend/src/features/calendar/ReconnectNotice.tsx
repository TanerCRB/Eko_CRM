import { useId } from "react";
import { messages } from "../../i18n/pl";
import { useLinkStart } from "./useLinkStart";

// The shell's reconnect notice (VIS-8; P2 SyncNotice): shown while the caller's own link reads
// "access lost", on every page, with no way to dismiss it; it goes only when the server reports
// another status (K-04). It names no customer, visit or account value.
export function ReconnectNotice() {
  const titleId = useId();
  const { state, start } = useLinkStart();
  return (
    <section className="sync-notice" aria-labelledby={titleId}>
      <p>
        <strong id={titleId}>{messages.calendarLink.noticeTitle}</strong>
        {messages.calendarLink.noticeBody}
      </p>
      {state.kind === "failed" ? (
        <p role="alert">{messages.calendarLink.startFailed[state.reason]}</p>
      ) : null}
      <button
        type="button"
        className="button button-primary"
        disabled={state.kind === "starting"}
        aria-busy={state.kind === "starting"}
        onClick={start}
      >
        {messages.calendarLink.relink}
      </button>
    </section>
  );
}
