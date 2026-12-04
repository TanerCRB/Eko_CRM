import { useState } from "react";
import { messages } from "../../i18n/pl";
import { ActionsList } from "./ActionsList";
import { useRemindersWritten } from "./remindersContext";
import { useActions } from "./useActions";

// P2 Follow-ups screen: every action the session may read (G-12 A: a rep its own customers', the
// manager all, with the owner on each card), in the server's order (D-1). The status, Overdue
// and marks on each card are the server's; after a change the list and the reminders are read
// again (EKO-4-05 K-07).
export function FollowUps() {
  const { state, reread, refresh } = useActions({ kind: "session" });
  const remindersWritten = useRemindersWritten();
  const [notice, setNotice] = useState<string | null>(null);
  return (
    <>
      <div className="page-heading">
        <h1>{messages.action.title}</h1>
        <p>{messages.action.intro}</p>
      </div>
      {notice === null ? null : (
        <p role="status" className="notice">
          {notice}
        </p>
      )}
      <ActionsList
        state={state}
        reread={reread}
        refresh={refresh}
        label={messages.action.list}
        empty={{ title: messages.action.emptyTitle, explanation: messages.action.emptyExplanation }}
        notFound={messages.action.loadFailed}
        onChanged={() => {
          setNotice(messages.action.statusChanged);
          reread();
          remindersWritten();
        }}
      />
    </>
  );
}
