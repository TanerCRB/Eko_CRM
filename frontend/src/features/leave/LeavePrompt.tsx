import { ConfirmDialog } from "../../components/ConfirmDialog";
import { messages } from "../../i18n/pl";
import { useWaitingLeave } from "../../routing/location";

// Asks before a move inside the application drops typed note text (EKO-4-13). Staying is the first
// answer, and Escape's; the text itself never reaches this dialog.
export function LeavePrompt() {
  const { asked, leave, stay } = useWaitingLeave();
  return asked ? (
    <ConfirmDialog
      open
      title={messages.leave.title}
      consequence={messages.leave.consequence}
      cancelLabel={messages.leave.stay}
      confirmLabel={messages.leave.discard}
      onCancel={stay}
      onConfirm={leave}
    />
  ) : null;
}
