import { useId, type ReactNode } from "react";
import { messages } from "../i18n/pl";
import { formatDate, type CalendarDate } from "../time/warsaw";
import { StatusBadge, type ActionStatus } from "./StatusBadge";
import "../styles/components.css";

interface ActionCardProps {
  description: string;
  status: ActionStatus;
  // The status as display text, named by the feature that knows the record's vocabulary.
  statusLabel: string;
  // A Europe/Warsaw calendar date `YYYY-MM-DD`, shown by warsaw.ts only; `null` when none.
  dueDate: CalendarDate | null;
  // Shown as given, never computed here (ACT-3).
  overdue: boolean;
  // `null` when no display name is given: the fixed fallback is shown instead.
  ownerName: string | null;
  authorName: string | null;
  // The stored manager mark, shown and never decided on (ACC-6).
  byManager: boolean;
  // What the feature offers on this action (status control, history), decided outside the card.
  children?: ReactNode;
}

// P2 FollowUpCard: description, status, due day, Overdue mark, owner and author, and the manager
// mark. Every value is a text child, so markup in a description is shown, never interpreted.
// Presentational: it reads no data and knows no wire shape (ADR-0001), as NoteCard.
export function ActionCard({
  description,
  status,
  statusLabel,
  dueDate,
  overdue,
  ownerName,
  authorName,
  byManager,
  children,
}: ActionCardProps) {
  const titleId = useId();
  const owner = ownerName ?? messages.action.unknownPerson;
  const author = authorName ?? messages.action.unknownPerson;
  return (
    <article className="action-card" aria-labelledby={titleId}>
      <h3 id={titleId} className="action-description">
        {description}
      </h3>
      <div className="action-card-header">
        <StatusBadge state={status} label={statusLabel} presentation="action" />
        {overdue ? <span className="overdue-mark">{messages.action.overdue}</span> : null}
      </div>
      <small className="action-due">
        {dueDate === null ? messages.action.noDueDate : messages.action.due(formatDate(dueDate))}
      </small>
      <small className="action-people">
        <span>{messages.action.owner(owner)}</span>
        {" · "}
        <span>{messages.action.author(author)}</span>
        {byManager ? (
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
