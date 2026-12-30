import { useEffect, useId, useRef, useState, type MouseEvent, type ReactNode } from "react";
import mark from "../assets/mark.svg";
import { messages } from "../i18n/pl";
import { Icon, type IconName } from "./icons";

export interface NavigationItem {
  href: string;
  label: string;
  current?: boolean;
  icon?: IconName;
  // A count shown as given and its spoken text; absent means no badge. The number is hidden from
  // the item's name and read as its description, so the destination keeps its name.
  badge?: { count: number; description: string } | undefined;
}

interface AppShellProps {
  // The section shown, after the "Pulpit" root of the breadcrumb; absent on the dashboard itself.
  section?: string | undefined;
  children: ReactNode;
  navigationItems?: readonly NavigationItem[];
  onNavigate?: (href: string) => void;
  // The topbar's "Znajdź klienta" action; absent means no trigger. The shell knows no destination.
  onFindCustomer?: () => void;
  // The signed-in account's area at the foot of the sidebar (P2 profile placement).
  account?: ReactNode;
  // A session-level notice above every page's content (P2 SyncNotice); absent means none.
  notice?: ReactNode;
}

const mobileNavigationQuery = "(max-width: 700px)";

export function AppShell({
  section,
  children,
  navigationItems = [{ href: "/", label: messages.dashboard, current: true }],
  onNavigate,
  onFindCustomer,
  account,
  notice,
}: AppShellProps) {
  const navId = useId();
  const menuRef = useRef<HTMLButtonElement>(null);
  const [navOpen, setNavOpen] = useState(false);
  const [mobileNavigation, setMobileNavigation] = useState(
    () => typeof window.matchMedia === "function" && window.matchMedia(mobileNavigationQuery).matches,
  );

  useEffect(() => {
    if (typeof window.matchMedia !== "function") {
      return;
    }
    const query = window.matchMedia(mobileNavigationQuery);
    const followViewport = (event: MediaQueryListEvent) => {
      setMobileNavigation(event.matches);
    };
    query.addEventListener("change", followViewport);
    return () => {
      query.removeEventListener("change", followViewport);
    };
  }, []);

  useEffect(() => {
    if (!navOpen) {
      return;
    }
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setNavOpen(false);
        menuRef.current?.focus();
      }
    };
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [navOpen]);

  const activateDestination = (href: string, event: MouseEvent<HTMLAnchorElement>) => {
    if (navOpen) {
      // The closed menu turns inert, so focus moves to its button and has a place to return to.
      menuRef.current?.focus();
    }
    setNavOpen(false);
    const ordinaryClick =
      event.button === 0 && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey;
    if (onNavigate && ordinaryClick) {
      event.preventDefault();
      onNavigate(href);
    }
  };

  return (
    <>
      <a className="skip-link" href="#main">
        {messages.skipToContent}
      </a>
      <nav
        id={navId}
        className="sidebar"
        data-open={navOpen}
        aria-label={messages.mainNavigation}
        inert={mobileNavigation && !navOpen}
      >
        <div className="brand">
          <img src={mark} alt="" width={39} height={39} />
          <div>
            <strong>
              <span className="sr-only">{messages.productName}</span>
              <span aria-hidden="true">
                eko<span className="brand-light">crm</span>
              </span>
            </strong>
            <small>{messages.productTagline}</small>
          </div>
        </div>
        <p className="nav-caption">{messages.navigationCaption}</p>
        {navigationItems.map((item) => {
          const badgeId = `${navId}-badge-${item.href}`;
          return (
            <a
              key={item.href}
              className="nav-link"
              href={item.href}
              aria-current={item.current ? "page" : undefined}
              aria-describedby={item.badge === undefined ? undefined : badgeId}
              onClick={(event) => {
                activateDestination(item.href, event);
              }}
            >
              {item.icon === undefined ? null : <Icon name={item.icon} />}
              <span>{item.label}</span>
              {item.badge === undefined ? null : (
                <>
                  <span className="nav-count" aria-hidden="true">
                    {item.badge.count}
                  </span>
                  <span id={badgeId} hidden>
                    {item.badge.description}
                  </span>
                </>
              )}
            </a>
          );
        })}
        {account}
      </nav>
      <div className="workspace">
        <header className="topbar">
          <button
            ref={menuRef}
            type="button"
            className="menu-button"
            aria-label={messages.toggleNavigation}
            aria-controls={navId}
            aria-expanded={navOpen}
            onClick={() => {
              setNavOpen((open) => !open);
            }}
          >
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">
              <path
                d="M4 7h16M4 12h16M4 17h16"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </svg>
          </button>
          <p className="breadcrumb">
            <span>{messages.dashboard}</span>
            {section === undefined ? null : (
              <>
                <Icon name="chevron" />
                <strong>{section}</strong>
              </>
            )}
          </p>
          {onFindCustomer === undefined ? null : (
            <button type="button" className="search-trigger" onClick={onFindCustomer}>
              <Icon name="search" />
              <span>{messages.findCustomer}</span>
            </button>
          )}
        </header>
        {notice}
        <main id="main" tabIndex={-1}>
          {children}
        </main>
      </div>
    </>
  );
}
