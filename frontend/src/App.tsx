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
import { findCustomer, useSearchFocusExpiry } from "./features/customers/searchFocus";
import { LeavePrompt } from "./features/leave/LeavePrompt";
import { holdsRep, useSession } from "./features/session/sessionContext";
import { DecisionPrompt } from "./features/visits/DecisionPrompt";
import { isVisitsPath, MY_DAY_PATH, VISITS_PATH } from "./features/visits/paths";
import { navigateTo, useLocationPath } from "./routing/location";

const Customers = lazy(() => import("./features/Klienci"));
const Visits = lazy(() => import("./features/Wizyty"));
const FollowUps = lazy(() => import("./features/Zadania"));
const GoogleCalendar = lazy(() => import("./features/KalendarzGoogle"));

interface AppProps {
  account?: ReactNode;
  // What the provider handed the link callback at page start, already out of the address bar.
  linkCallback?: LinkCallback | null;
}

// The server's count on the Zadania item (EKO-1-42 G-1 A), only once a read answered; nothing due,
// a read still pending and a failed read all carry no badge.
function remindersBadge(state: RemindersState | undefined) {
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
  useSearchFocusExpiry(path);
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
          : undefined;

  return (
    <AppShell
      section={section}
      navigationItems={[
        { href: "/", label: messages.dashboard, icon: "home", current: dashboardActive },
        { href: MY_DAY_PATH, label: messages.myDay, icon: "sun", current: path === MY_DAY_PATH },
        { href: CUSTOMERS_PATH, label: messages.customers, icon: "users", current: customersActive },
        {
          href: VISITS_PATH,
          label: messages.visits,
          icon: "calendar",
          current: visitsActive && path !== MY_DAY_PATH,
        },
        {
          href: FOLLOW_UPS_PATH,
          label: messages.action.title,
          icon: "task",
          current: followUpsActive,
          badge: remindersBadge(reminders?.state),
        },
        // EKO-5-01 K-03: the link UI is shown to a rep only; the server decides every request.
        ...(rep
          ? [
              {
                href: CALENDAR_PATH,
                label: messages.calendarLink.title,
                icon: "link" as const,
                current: calendarActive,
              },
            ]
          : []),
      ]}
      onNavigate={navigateTo}
      onFindCustomer={() => {
        findCustomer(path);
      }}
      account={account}
      notice={
        <>
          {accessLost(linkStatus) ? (
            <ReconnectNotice />
          ) : linkHeld(linkStatus) ? (
            <HeldNotice />
          ) : null}
          <DecisionPrompt />
          <LeavePrompt />
        </>
      }
    >
      {dashboardActive ? (
        <>
          <div className="page-heading">
            <h1>{messages.dashboard}</h1>
            <p>{messages.dashboardIntro}</p>
          </div>
          {reminders === null ? null : <RemindersArea reminders={reminders} />}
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
