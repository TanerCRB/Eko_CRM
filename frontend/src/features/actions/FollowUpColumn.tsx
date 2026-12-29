import { useId, useRef } from "react";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { FOLLOW_UPS_PATH } from "./paths";
import type { Reminders } from "./remindersContext";
import { RemindersEntries } from "./RemindersEntries";

// My day's second column (EKO-4-10 C-2 A): the reminders read the provider already holds, shown
// read-only exactly as the landing screen's area shows it, and one plain link to Follow-ups. It
// writes nothing and reads nothing itself but a retry of that read when it failed (C-5, C-7); no
// count of its own (G-4 A).
export function FollowUpColumn({ reminders }: { reminders: Reminders }) {
  const titleId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  return (
    <section className="follow-up-column" aria-labelledby={titleId}>
      <h2 id={titleId} ref={headingRef}>{messages.reminders.columnTitle}</h2>
      <p>{messages.reminders.intro}</p>
      <RemindersEntries
        reminders={reminders}
        listLabel={messages.reminders.columnTitle}
        headingRef={headingRef}
      />
      <a
        className="text-link"
        href={FOLLOW_UPS_PATH}
        onClick={(event) => {
          followLink(event, FOLLOW_UPS_PATH);
        }}
      >
        {messages.reminders.allFollowUps}
      </a>
    </section>
  );
}
