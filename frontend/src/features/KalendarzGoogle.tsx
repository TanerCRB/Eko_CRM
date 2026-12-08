import { messages } from "../i18n/pl";
import { useLocationPath } from "../routing/location";
import type { LinkCallback } from "./calendar/callback";
import { CalendarLinkScreen } from "./calendar/CalendarLinkScreen";
import { LinkCallbackPage } from "./calendar/LinkCallbackPage";
import { LINK_CALLBACK_PATH } from "./calendar/paths";

// The lazy Google Calendar destination (EKO-5-01): the link screen and the provider's callback.
export default function KalendarzGoogle({ callback }: { callback: LinkCallback | null }) {
  const path = useLocationPath();
  return (
    <>
      <div className="page-heading">
        <h1>{messages.calendarLink.title}</h1>
      </div>
      {path === LINK_CALLBACK_PATH ? <LinkCallbackPage callback={callback} /> : <CalendarLinkScreen />}
    </>
  );
}
