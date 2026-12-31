import { useSyncExternalStore } from "react";
import { mustAsk, onNothingUnsaved, waiveNextLeave } from "./unsaved";

// The SPA's one client-side navigation: the shell and every screen read the same location, so a
// screen that navigates needs no handle on the shell. A move to another path while typed text is
// unsaved waits for the user's answer (EKO-4-13); LeavePrompt asks it.
const listeners = new Set<() => void>();
let shown = { path: "", href: "" };
// The addresses of this document's history entries and the shown one's place among them, so Forward
// is told from Back. Page memory only: nothing is written into the history itself (ADR-0005-C13).
let entries: string[] = [];
let at = 0;
// The move waiting for the user's answer; null when none is.
let waiting: (() => void) | null = null;

// Where the address the browser moved to stands: the nearest such entry, the earlier of two. An
// unknown one on the shown path is a fragment link's new entry; any other is from before a reload.
function placeOf(href: string): number {
  const before = entries.lastIndexOf(href, at);
  const after = entries.indexOf(href, at + 1);
  if (before >= 0 && (after < 0 || at - before <= after - at)) {
    return before;
  }
  if (after >= 0) {
    return after;
  }
  if (window.location.pathname === shown.path) {
    entries = [...entries.slice(0, at + 1), href];
    return at + 1;
  }
  entries = [href, ...entries];
  at += 1;
  return 0;
}

function push(href: string): void {
  window.history.pushState(null, "", href);
  entries = [...entries.slice(0, at + 1), window.location.href];
  at += 1;
}

function announce(): void {
  shown = { path: window.location.pathname, href: window.location.href };
  for (const listener of listeners) {
    listener();
  }
}

function ask(move: () => void): void {
  waiting = move;
  for (const listener of listeners) {
    listener();
  }
}

// The browser has already moved when it says so. A Forward is undone by going back as far, which
// arrives here as a move to the shown path and asks nothing; a Back by
// pushing the shown entry again at once, so going back once more lands on the entry asked for.
function popped(): void {
  const place = placeOf(window.location.href);
  if (window.location.pathname !== shown.path && mustAsk()) {
    const steps = place - at;
    if (steps > 0) {
      window.history.go(-steps);
      ask(() => {
        waiveNextLeave();
        window.history.go(steps);
      });
      return;
    }
    at = place;
    push(shown.href);
    ask(() => {
      waiveNextLeave();
      window.history.back();
    });
    return;
  }
  at = place;
  announce();
}

function subscribe(onChange: () => void): () => void {
  if (listeners.size === 0) {
    shown = { path: window.location.pathname, href: window.location.href };
    entries = [shown.href];
    at = 0;
    window.addEventListener("popstate", popped);
  }
  listeners.add(onChange);
  return () => {
    listeners.delete(onChange);
    if (listeners.size === 0) {
      window.removeEventListener("popstate", popped);
      waiting = null;
    }
  };
}

// The shown path, not the browser's, which is briefly elsewhere while a Forward is undone.
function currentPath(): string {
  return listeners.size === 0 ? window.location.pathname : shown.path;
}

export function useLocationPath(): string {
  return useSyncExternalStore(subscribe, currentPath);
}

// `onLeave` runs just before the location changes, and never when the user chose to stay.
export function navigateTo(href: string, onLeave?: () => void): void {
  const move = () => {
    onLeave?.();
    push(href);
    announce();
  };
  if (new URL(href, window.location.href).pathname === window.location.pathname) {
    move();
  } else {
    leaveBy(move);
  }
}

// Makes a move that drops the page's memory, once the user agreed when typed text is unsaved.
export function leaveBy(move: () => void): void {
  if (mustAsk()) {
    ask(move);
  } else {
    move();
  }
}

function isWaiting(): boolean {
  return waiting !== null;
}

// Whether a move waits for the user's answer, and the two answers.
export function useWaitingLeave(): { asked: boolean; leave: () => void; stay: () => void } {
  return { asked: useSyncExternalStore(subscribe, isWaiting), leave, stay };
}

function leave(): void {
  const move = waiting;
  stay();
  move?.();
}

// The text was saved while the question stood: nothing is lost any more, so the move is made.
onNothingUnsaved(() => {
  if (waiting !== null) {
    leave();
  }
});

function stay(): void {
  waiting = null;
  for (const listener of listeners) {
    listener();
  }
}

// An ordinary click on an in-app link is taken over; a modified or middle click keeps the
// browser's own handling (a new tab, a download).
export function followLink(
  event: {
    button: number;
    altKey: boolean;
    ctrlKey: boolean;
    metaKey: boolean;
    shiftKey: boolean;
    preventDefault: () => void;
  },
  href: string,
): void {
  const ordinaryClick =
    event.button === 0 && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey;
  if (ordinaryClick) {
    event.preventDefault();
    navigateTo(href);
  }
}
