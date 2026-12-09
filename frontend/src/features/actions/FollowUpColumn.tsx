import { useId } from "react";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { FOLLOW_UPS_PATH } from "./paths";
import type { RemindersState } from "./remindersContext";
import { RemindersEntries } from "./RemindersEntries";

// My day's second column (EKO-4-10 C-2 A): the reminders read the provider already holds, shown
// read-only exactly as the landing screen's area shows it, and one plain link to Follow-ups. It
// reads nothing itself and writes nothing (C-5, C-7); no count of its own (G-4 A).
export function FollowUpColumn({ state }: { state: RemindersState }) {
  const titleId = useId();
  return (
    <section className="follow-up-column" aria-labelledby={titleId}>
      <h2 id={titleId}>{messages.reminders.columnTitle}</h2>
      <p>{messages.reminders.intro}</p>
      <RemindersEntries state={state} listLabel={messages.reminders.columnTitle} />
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
