import type { ReactNode } from "react";
import { messages } from "../i18n/pl";
import { formatInstant } from "../time/warsaw";
import "../styles/components.css";

interface NoteCardProps {
  // `null` when the answer names no author (G-8 A): the fixed fallback is shown instead.
  authorName: string | null;
  // The RFC 3339 instant the answer carries, shown in Europe/Warsaw by warsaw.ts only.
  createdAt: string;
  text: string;
  // The stored manager mark, shown and never decided on (ADR-0003-C45).
  byManager: boolean;
  // What the note hangs from, as display text; left out where the screen already says it.
  context?: string | undefined;
  // What the feature offers on this note, decided from the server's answer, never here.
  action?: ReactNode | undefined;
}

// P2 NoteCard: author, manager mark, Warsaw time, and the text. Every value is a text child, so
// markup in a note is shown, never interpreted. Presentational: it reads no data.
export function NoteCard({ authorName, createdAt, text, byManager, context, action }: NoteCardProps) {
  const author = authorName ?? messages.note.unknownAuthor;
  const when = formatInstant(createdAt);
  return (
    <article className="note-card" aria-label={messages.note.cardLabel(author, when)}>
      <div className="note-card-header">
        <strong className="note-author">{author}</strong>
        {byManager ? <span className="manager-label">{messages.note.managerMark}</span> : null}
      </div>
      <small className="note-meta">
        <time dateTime={createdAt}>{when}</time>
        {context === undefined ? null : ` · ${context}`}
      </small>
      <p className="note-text">{text}</p>
      {action === undefined ? null : <div className="note-card-action">{action}</div>}
    </article>
  );
}
