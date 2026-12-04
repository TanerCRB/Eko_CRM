import { useId } from "react";
import { ActionCard } from "../../components/ActionCard";
import { EmptyState } from "../../components/EmptyState";
import { messages } from "../../i18n/pl";
import { BADGE } from "./badge";
import type { RemindersState } from "./remindersContext";

// The landing screen's due list (G-3 A, G-6 A): always present, never dismissable, in the
// server's order with each entry's Overdue and manager mark as the server gave them. A failed
// read is a load error, never "nothing due" (K-06).
export function RemindersArea({ state }: { state: RemindersState }) {
  const titleId = useId();
  return (
    <section className="reminders" aria-labelledby={titleId}>
      <h2 id={titleId}>{messages.reminders.title}</h2>
      <p>{messages.reminders.intro}</p>
      {state.kind === "loading" ? <p role="status">{messages.loading}</p> : null}
      {state.kind === "failed" ? (
        <p role="alert" className="form-alert">
          {messages.reminders.loadFailed}
        </p>
      ) : null}
      {state.kind === "read" && state.actions.length === 0 ? (
        <EmptyState
          title={messages.reminders.nothingDue}
          explanation={messages.reminders.nothingDueExplanation}
        />
      ) : null}
      {state.kind === "read" && state.actions.length > 0 ? (
        <ul className="action-list" aria-label={messages.reminders.title}>
          {state.actions.map((action) => (
            <li key={action.id}>
              <ActionCard
                description={action.description}
                status={BADGE[action.status]}
                statusLabel={messages.action.status[action.status]}
                dueDate={action.due_date}
                overdue={action.overdue}
                ownerName={action.owner_name}
                authorName={action.author_name}
                byManager={action.by_manager}
              />
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
