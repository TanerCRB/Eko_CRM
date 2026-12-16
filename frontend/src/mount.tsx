import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { RemindersProvider } from "./features/actions/RemindersProvider";
import { takeLinkCallback } from "./features/calendar/callback";
import { LinkStatusProvider } from "./features/calendar/LinkStatusProvider";
import { AccountPanel } from "./features/session/AccountPanel";
import { LOGIN_FAILED_PATH, LoginFailed } from "./features/session/LoginFailed";
import { SessionGate } from "./features/session/SessionGate";
import { SessionContext } from "./features/session/sessionContext";
import { DecisionProvider } from "./features/visits/DecisionProvider";

const ROOT_ID = "root";

export function mount(page: Document): () => void {
  const container = page.getElementById(ROOT_ID);
  if (container === null) {
    throw new Error(`No element with id "${ROOT_ID}" to mount the application into`);
  }
  // Before the session gate can start a login: its `return_to` then carries no `code` or `state`.
  const linkCallback = takeLinkCallback(page.location, window.history);
  const root = createRoot(container);
  root.render(
    <StrictMode>
      {page.location.pathname === LOGIN_FAILED_PATH ? (
        <LoginFailed />
      ) : (
        <SessionGate>
          {(session) => (
            <SessionContext value={session}>
              <RemindersProvider>
                <LinkStatusProvider>
                  <DecisionProvider>
                    <App account={<AccountPanel session={session} />} linkCallback={linkCallback} />
                  </DecisionProvider>
                </LinkStatusProvider>
              </RemindersProvider>
            </SessionContext>
          )}
        </SessionGate>
      )}
    </StrictMode>,
  );
  return () => {
    root.unmount();
  };
}
