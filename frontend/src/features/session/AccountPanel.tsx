import { createPortal } from "react-dom";
import { type SessionInfo } from "../../api/auth";
import { Icon } from "../../components/icons";
import { Toast } from "../../components/Toast";
import { messages } from "../../i18n/pl";
import { initials, roleLabel } from "./profile";
import { useLogout } from "./useLogout";

// The panel shows the caller's name and one role line; the roles decide nothing here. Without
// `roles` (a caller that has none to give) no role line is shown.
interface AccountPanelProps {
  session: Pick<SessionInfo, "subject" | "name"> & Partial<Pick<SessionInfo, "roles">>;
}

export function displayName(name: string | null): string {
  const trimmed = name?.trim() ?? "";
  return trimmed === "" ? messages.account.unnamedUser : trimmed;
}

export function AccountPanel({ session }: AccountPanelProps) {
  const { pending, failed, signOut } = useLogout();
  const letters = initials(session.name);
  const role = roleLabel(session.roles ?? []);

  return (
    <section className="profile" aria-label={messages.account.label}>
      <div className="profile-person">
        <span className="avatar avatar-person" aria-hidden="true">
          {letters ?? <Icon name="person" />}
        </span>
        <div className="profile-text">
          <strong className="profile-name">{displayName(session.name)}</strong>
          {role === null ? null : <small className="profile-role">{role}</small>}
        </div>
      </div>
      <button
        type="button"
        className="nav-link profile-logout"
        disabled={pending}
        aria-busy={pending}
        onClick={signOut}
      >
        {messages.account.logout}
      </button>
      {failed ? createPortal(<Toast message={messages.account.logoutFailed} />, document.body) : null}
    </section>
  );
}
