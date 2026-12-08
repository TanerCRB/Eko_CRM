import { useId } from "react";
import { messages } from "../../i18n/pl";

// The shell's held notice (EKO-5-02, Q-A5 A): shown while the caller's own link reads "held", on
// every page, with no way to dismiss it and no action, since a relink is held as well (D-7). It
// names no customer, visit or account value.
export function HeldNotice() {
  const titleId = useId();
  return (
    <section className="sync-notice" aria-labelledby={titleId}>
      <p>
        <strong id={titleId}>{messages.calendarLink.heldTitle}</strong>
        {messages.calendarLink.heldBody}
      </p>
    </section>
  );
}
