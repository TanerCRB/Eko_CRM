import { ActionCard } from "../../components/ActionCard";
import { EmptyState } from "../../components/EmptyState";
import { messages } from "../../i18n/pl";
import { BADGE } from "./badge";
import type { RemindersState } from "./remindersContext";

// The reminders read's four states, shared by the landing screen's area and My day's column so
// both show one answer the same way: in the server's order with each entry's Overdue and manager
// mark as the server gave them, nothing filtered, capped or added. A failed read is a load error,
// never "nothing due" (EKO-4-05 K-06). Entries carry no control: what may change an action is
// offered on the Follow-ups screen only.
export function RemindersEntries({ state, listLabel }: { state: RemindersState; listLabel: string }) {
  return (
    <>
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
        <ul className="action-list" aria-label={listLabel}>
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
    </>
  );
}
