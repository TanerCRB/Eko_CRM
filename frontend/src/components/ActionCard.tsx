import { useId, type ReactNode } from "react";
import type { Action } from "../api/actions";
import { messages } from "../i18n/pl";
import { formatDate } from "../time/warsaw";
import { StatusBadge, type ActionStatus } from "./StatusBadge";
import "../styles/components.css";

// The badge's P2 names for the API's status values.
const BADGE: Record<Action["status"], ActionStatus> = {
  to_do: "todo",
  in_progress: "progress",
  done: "done",
  cancelled: "cancelled",
};

interface ActionCardProps {
  action: Action;
  // What the feature offers on this action (status control, history), decided outside the card.
  children?: ReactNode;
}

// P2 FollowUpCard: description, status, due day, Overdue mark, owner and author, and the manager
// mark. Every value is the server's and is shown, never decided: the due day goes through
// warsaw.ts only, the Overdue mark and the manager mark follow their flags. Every value is a text
// child, so markup in a description is shown, never interpreted. Presentational: it reads no data.
export function ActionCard({ action, children }: ActionCardProps) {
  const titleId = useId();
  const owner = action.owner_name ?? messages.action.unknownPerson;
  const author = action.author_name ?? messages.action.unknownPerson;
  return (
    <article className="action-card" aria-labelledby={titleId}>
      <h3 id={titleId} className="action-description">
        {action.description}
      </h3>
      <div className="action-card-header">
        <StatusBadge
          state={BADGE[action.status]}
          label={messages.action.status[action.status]}
          presentation="action"
        />
        {action.overdue ? <span className="overdue-mark">{messages.action.overdue}</span> : null}
      </div>
      <small className="action-due">
        {action.due_date === null
          ? messages.action.noDueDate
          : messages.action.due(formatDate(action.due_date))}
      </small>
      <small className="action-people">
        <span>{messages.action.owner(owner)}</span>
        {" · "}
        <span>{messages.action.author(author)}</span>
        {action.by_manager ? (
          <>
            {" "}
            <span className="manager-label">{messages.action.managerMark}</span>
          </>
        ) : null}
      </small>
      {children}
    </article>
  );
}
