import { useId } from "react";
import { messages } from "../../i18n/pl";

// The shell's held notice (EKO-5-02, Q-A5 A): shown while the caller's own link reads "held", on
// every page, with no way to dismiss it and no action. Held means the relink comparison is still
// pending, or none of the owner's events were found (a different account, until EKO-5-09); the text
// (EKO-5-05 C-10) tells the rep to relink the previous account. It names no customer, visit or
// account value.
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
