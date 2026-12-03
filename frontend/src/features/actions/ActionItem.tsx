import { useId, useRef, useState } from "react";
import { changeActionStatus, type Action } from "../../api/actions";
import { ActionCard } from "../../components/ActionCard";
import { Button } from "../../components/Button";
import { messages } from "../../i18n/pl";
import { useSession } from "../session/sessionContext";
import { ActionHistoryPanel } from "./ActionHistoryPanel";
import { BADGE } from "./badge";
import { offeredTransitions } from "./transitions";

type ChangeResult = Awaited<ReturnType<typeof changeActionStatus>>;
type Refusal = Exclude<ChangeResult, { kind: "changed" }>["kind"];

// Each refused change has its own text (K-06): 403, 404, the glossary's 409, and a failure.
const REFUSALS: Record<Refusal, string> = {
  notPermitted: messages.action.changeNotPermitted,
  notFound: messages.action.actionNotFound,
  transitionRefused: messages.action.transitionRefused,
  failed: messages.action.changeFailed,
};

interface ActionItemProps {
  action: Action;
  // Called once the server accepted a change; the screen reads its list again.
  onChanged: () => void;
  // Called with the refusal's text when the server says the shown status or scope is stale (409,
  // 404); the list is read again while this card stays mounted and keeps the message (R-01).
  onStale: (text: string) => void;
}

// One action with the status changes offered to this session and its history on request. One
// change per click: while one is pending a further click, a double click included, is dropped
// (the ref holds before React renders the disabled buttons). A refusal stays on this card; a 409 or
// 404 also has the list read again, so the card shows the stored status and what it offers.
export function ActionItem({ action, onChanged, onStale }: ActionItemProps) {
  const session = useSession();
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [historyShown, setHistoryShown] = useState(false);
  const inFlight = useRef(false);
  const historyId = useId();
  const offered = offeredTransitions(action, session);

  async function change(status: Action["status"]) {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    setBusy(true);
    setRefusal(null);
    const result = await changeActionStatus(action.id, status);
    inFlight.current = false;
    setBusy(false);
    if (result.kind === "changed") {
      onChanged();
      return;
    }
    setRefusal(result.kind);
    if (result.kind === "transitionRefused" || result.kind === "notFound") {
      onStale(REFUSALS[result.kind]);
    }
  }

  return (
    <ActionCard
      description={action.description}
      status={BADGE[action.status]}
      statusLabel={messages.action.status[action.status]}
      dueDate={action.due_date}
      overdue={action.overdue}
      ownerName={action.owner_name}
      authorName={action.author_name}
      byManager={action.by_manager}
    >
      {refusal === null ? null : (
        <p role="alert" className="form-alert">
          {REFUSALS[refusal]}
        </p>
      )}
      {offered.length === 0 ? null : (
        <div role="group" aria-label={messages.action.changeStatus} className="action-status-control">
          {offered.map((status) => (
            <Button
              key={status}
              label={messages.action.status[status]}
              disabled={busy}
              aria-busy={busy}
              onClick={() => {
                void change(status);
              }}
            />
          ))}
        </div>
      )}
      <Button
        variant="ghost"
        label={historyShown ? messages.action.history.hide : messages.action.history.show}
        aria-expanded={historyShown}
        aria-controls={historyId}
        onClick={() => {
          setHistoryShown((shown) => !shown);
        }}
      />
      <div id={historyId}>{historyShown ? <ActionHistoryPanel actionId={action.id} /> : null}</div>
    </ActionCard>
  );
}
