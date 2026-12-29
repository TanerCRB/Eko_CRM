import { useId, useRef } from "react";
import { messages } from "../../i18n/pl";
import type { Reminders } from "./remindersContext";
import { RemindersEntries } from "./RemindersEntries";

// The landing screen's due list (G-3 A, G-6 A): always present, never dismissable, in the
// server's order with each entry's Overdue and manager mark as the server gave them. A failed
// read is a load error, never "nothing due" (K-06).
export function RemindersArea({ reminders }: { reminders: Reminders }) {
  const titleId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  return (
    <section className="reminders" aria-labelledby={titleId}>
      <h2 id={titleId} ref={headingRef}>{messages.reminders.title}</h2>
      <p>{messages.reminders.intro}</p>
      <RemindersEntries
        reminders={reminders}
        listLabel={messages.reminders.title}
        headingRef={headingRef}
      />
    </section>
  );
}
