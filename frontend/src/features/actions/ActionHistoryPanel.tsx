import { useEffect, useState } from "react";
import { readActionHistory } from "../../api/actions";
import { messages } from "../../i18n/pl";
import { formatInstant } from "../../time/warsaw";

type HistoryResult = Awaited<ReturnType<typeof readActionHistory>>;
type HistoryState = { kind: "loading" } | HistoryResult;

// One action's status changes, oldest first as the server answers them (ACT-2), read when opened.
// A row's manager mark is the answer's `by_manager`, never the session's roles (ACC-6); its time is
// shown in Europe/Warsaw through warsaw.ts.
export function ActionHistoryPanel({ actionId }: { actionId: string }) {
  const [answer, setAnswer] = useState<{ id: string; result: HistoryResult } | null>(null);

  useEffect(() => {
    let current = true;
    void readActionHistory(actionId).then((result) => {
      if (current) {
        setAnswer({ id: actionId, result });
      }
    });
    return () => {
      current = false;
    };
  }, [actionId]);

  const state: HistoryState = answer?.id === actionId ? answer.result : { kind: "loading" };
  if (state.kind === "loading") {
    return <p role="status">{messages.loading}</p>;
  }
  if (state.kind === "notFound") {
    return <p role="alert">{messages.action.history.notFound}</p>;
  }
  if (state.kind === "failed") {
    return <p role="alert">{messages.action.history.loadFailed}</p>;
  }
  if (state.changes.length === 0) {
    return <p>{messages.action.history.empty}</p>;
  }
  return (
    <ol className="action-history" aria-label={messages.action.history.list}>
      {state.changes.map((change, index) => (
        // A change has no identifier of its own; its place in the recorded order is its identity.
        <li key={`${String(index)}|${change.changed_at}`}>
          <span>
            {messages.action.history.change(
              messages.action.status[change.from_status],
              messages.action.status[change.to_status],
            )}
          </span>
          {" · "}
          <span>{change.changer_name ?? messages.action.unknownPerson}</span>
          {change.by_manager ? (
            <>
              {" "}
              <span className="manager-label">{messages.action.managerMark}</span>
            </>
          ) : null}
          {" · "}
          <time dateTime={change.changed_at}>{formatInstant(change.changed_at)}</time>
        </li>
      ))}
    </ol>
  );
}
