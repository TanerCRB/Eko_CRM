import { lazy, Suspense, type ReactNode } from "react";
import { AppShell } from "./components/AppShell";
import { messages } from "./i18n/pl";
import { FOLLOW_UPS_PATH } from "./features/actions/paths";
import { RemindersArea } from "./features/actions/RemindersArea";
import { useReminders, type RemindersState } from "./features/actions/remindersContext";
import type { LinkCallback } from "./features/calendar/callback";
import { HeldNotice } from "./features/calendar/HeldNotice";
import { accessLost, linkHeld, useLinkStatus } from "./features/calendar/linkStatusContext";
import { CALENDAR_PATH, isCalendarPath } from "./features/calendar/paths";
import { ReconnectNotice } from "./features/calendar/ReconnectNotice";
import { CUSTOMERS_PATH } from "./features/customers/paths";
import { holdsRep, useSession } from "./features/session/sessionContext";
import { isVisitsPath, MY_DAY_PATH, VISITS_PATH } from "./features/visits/paths";
import { followLink, navigateTo, useLocationPath } from "./routing/location";

const Customers = lazy(() => import("./features/Klienci"));
const Visits = lazy(() => import("./features/Wizyty"));
const FollowUps = lazy(() => import("./features/Zadania"));
const GoogleCalendar = lazy(() => import("./features/KalendarzGoogle"));

interface AppProps {
  account?: ReactNode;
  // What the provider handed the link callback at page start, already out of the address bar.
  linkCallback?: LinkCallback | null;
}

function DestinationLink({ href, label }: { href: string; label: string }) {
  return (
    <a
      className="button button-leaf lazy-destination"
      href={href}
      onClick={(event) => {
        followLink(event, href);
      }}
    >
      {label}
    </a>
  );
}

// The server's count on the "/" item (G-6 A, D-2 (i)), only once a read answered; nothing due, a
// read still pending and a failed read all carry no badge.
function dashboardBadge(state: RemindersState | undefined) {
  if (state?.kind !== "read" || state.count === 0) {
    return undefined;
  }
  return { count: state.count, description: messages.reminders.badge(state.count) };
}

export function App({ account, linkCallback = null }: AppProps = {}) {
  const path = useLocationPath();
  const reminders = useReminders();
  const linkStatus = useLinkStatus();
  const rep = holdsRep(useSession());
  const customersActive = path === CUSTOMERS_PATH || path.startsWith(`${CUSTOMERS_PATH}/`);
  const visitsActive = isVisitsPath(path);
  const followUpsActive = path === FOLLOW_UPS_PATH;
  const calendarActive = isCalendarPath(path);
  const dashboardActive = !customersActive && !visitsActive && !followUpsActive && !calendarActive;
  const section = customersActive
    ? messages.customers
    : visitsActive
      ? path === MY_DAY_PATH
        ? messages.myDay
        : messages.visits
      : followUpsActive
        ? messages.action.title
        : calendarActive
          ? messages.calendarLink.title
          : messages.dashboard;

  return (
    <AppShell
      section={section}
      navigationItems={[
        {
          href: "/",
          label: messages.dashboard,
          current: dashboardActive,
          badge: dashboardBadge(reminders?.state),
        },
      ]}
      onNavigate={navigateTo}
      account={account}
      notice={
        accessLost(linkStatus) ? <ReconnectNotice /> : linkHeld(linkStatus) ? <HeldNotice /> : null
      }
    >
      {dashboardActive ? (
        <>
          <div className="page-heading">
            <h1>{messages.dashboard}</h1>
            <p>{messages.dashboardIntro}</p>
          </div>
          {reminders === null ? null : <RemindersArea state={reminders.state} />}
          <section className="welcome-panel" aria-labelledby="welcome-title">
            <h2 id="welcome-title">{messages.welcomeTitle}</h2>
            <p>{messages.welcomeBody}</p>
            <DestinationLink href={MY_DAY_PATH} label={messages.myDay} />
            <DestinationLink href={VISITS_PATH} label={messages.visits} />
            <DestinationLink href={CUSTOMERS_PATH} label={messages.customers} />
            <DestinationLink href={FOLLOW_UPS_PATH} label={messages.action.title} />
            {rep ? <DestinationLink href={CALENDAR_PATH} label={messages.calendarLink.title} /> : null}
          </section>
        </>
      ) : (
        <Suspense fallback={<p role="status">{messages.loading}</p>}>
          {customersActive ? (
            <Customers />
          ) : followUpsActive ? (
            <FollowUps />
          ) : calendarActive ? (
            <GoogleCalendar callback={linkCallback} />
          ) : (
            <Visits />
          )}
        </Suspense>
      )}
    </AppShell>
  );
}
