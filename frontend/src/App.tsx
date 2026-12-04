import { lazy, Suspense, type ReactNode } from "react";
import { AppShell } from "./components/AppShell";
import { messages } from "./i18n/pl";
import { FOLLOW_UPS_PATH } from "./features/actions/paths";
import { RemindersArea } from "./features/actions/RemindersArea";
import { useReminders, type RemindersState } from "./features/actions/remindersContext";
import { CUSTOMERS_PATH } from "./features/customers/paths";
import { isVisitsPath, MY_DAY_PATH, VISITS_PATH } from "./features/visits/paths";
import { followLink, navigateTo, useLocationPath } from "./routing/location";

const Customers = lazy(() => import("./features/Klienci"));
const Visits = lazy(() => import("./features/Wizyty"));
const FollowUps = lazy(() => import("./features/Zadania"));

interface AppProps {
  account?: ReactNode;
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

export function App({ account }: AppProps = {}) {
  const path = useLocationPath();
  const reminders = useReminders();
  const customersActive = path === CUSTOMERS_PATH || path.startsWith(`${CUSTOMERS_PATH}/`);
  const visitsActive = isVisitsPath(path);
  const followUpsActive = path === FOLLOW_UPS_PATH;
  const dashboardActive = !customersActive && !visitsActive && !followUpsActive;
  const section = customersActive
    ? messages.customers
    : visitsActive
      ? path === MY_DAY_PATH
        ? messages.myDay
        : messages.visits
      : followUpsActive
        ? messages.action.title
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
          </section>
        </>
      ) : (
        <Suspense fallback={<p role="status">{messages.loading}</p>}>
          {customersActive ? <Customers /> : followUpsActive ? <FollowUps /> : <Visits />}
        </Suspense>
      )}
    </AppShell>
  );
}
