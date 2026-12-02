import { useState } from "react";
import { Button } from "../../components/Button";
import { EmptyState } from "../../components/EmptyState";
import { messages } from "../../i18n/pl";
import { ActionItem } from "./ActionItem";
import type { ActionsState } from "./useActions";

interface ActionsListProps {
  state: ActionsState;
  reread: () => void;
  // Reads the list again while the current one stays shown (R-01).
  refresh: () => void;
  label: string;
  empty: { title: string; explanation: string };
  notFound: string;
  onChanged: () => void;
}

// A list of actions in all four states: loading, a failure with a retry (never an empty list that
// looks like "no actions"), empty, and the actions in the server's order (D-1), keyed by id. A
// change refused because the shown status or scope is stale is followed by a refresh; the card
// keeps its message, and when the action has left the list the message is shown above it.
export function ActionsList({
  state,
  reread,
  refresh,
  label,
  empty,
  notFound,
  onChanged,
}: ActionsListProps) {
  const [refused, setRefused] = useState<{ actionId: string; text: string } | null>(null);

  if (state.kind === "loading") {
    return <p role="status">{messages.loading}</p>;
  }
  if (state.kind === "failed") {
    return (
      <div role="alert" className="form-alert">
        <p>{messages.action.loadFailed}</p>
        <Button label={messages.action.retry} onClick={reread} />
      </div>
    );
  }
  if (state.kind === "notFound") {
    return (
      <p role="alert" className="form-alert">
        {notFound}
      </p>
    );
  }
  const left =
    refused !== null && !state.actions.some((action) => action.id === refused.actionId);
  return (
    <>
      {left ? (
        <p role="alert" className="form-alert">
          {refused.text}
        </p>
      ) : null}
      {state.actions.length === 0 ? (
        <EmptyState title={empty.title} explanation={empty.explanation} />
      ) : (
        <ul className="action-list" aria-label={label}>
          {state.actions.map((action) => (
            <li key={action.id}>
              <ActionItem
                action={action}
                onChanged={() => {
                  setRefused(null);
                  onChanged();
                }}
                onStale={(text) => {
                  setRefused({ actionId: action.id, text });
                  refresh();
                }}
              />
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
