import { Button } from "../../components/Button";
import { EmptyState } from "../../components/EmptyState";
import { messages } from "../../i18n/pl";
import { ActionItem } from "./ActionItem";
import type { ActionsState } from "./useActions";

interface ActionsListProps {
  state: ActionsState;
  reread: () => void;
  label: string;
  empty: { title: string; explanation: string };
  notFound: string;
  onChanged: () => void;
}

// A list of actions in all four states: loading, a failure with a retry (never an empty list that
// looks like "no actions"), empty, and the actions in the server's order (D-1), keyed by id.
export function ActionsList({ state, reread, label, empty, notFound, onChanged }: ActionsListProps) {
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
  if (state.actions.length === 0) {
    return <EmptyState title={empty.title} explanation={empty.explanation} />;
  }
  return (
    <ul className="action-list" aria-label={label}>
      {state.actions.map((action) => (
        <li key={action.id}>
          <ActionItem action={action} onChanged={onChanged} />
        </li>
      ))}
    </ul>
  );
}
