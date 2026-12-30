import { useEffect } from "react";

// Which mounted screens hold typed text that leaving the page would drop (EKO-4-13). Only the fact
// is kept here, never the text, and in page memory only (ADR-0005-C13).
const holders = new Set<symbol>();
let waived = false;
let released: (() => void) | null = null;

// The browser's own warning on a reload, a closed tab or a navigation out of the application.
function warn(event: BeforeUnloadEvent): void {
  event.preventDefault();
}

function hold(): () => void {
  const holder = Symbol("unsaved text");
  if (holders.size === 0) {
    window.addEventListener("beforeunload", warn);
  }
  holders.add(holder);
  waived = false;
  return () => {
    holders.delete(holder);
    if (holders.size === 0) {
      window.removeEventListener("beforeunload", warn);
      // Later than this commit, so a screen being replaced or unmounted has settled first.
      queueMicrotask(() => {
        if (holders.size === 0) {
          released?.();
        }
      });
    }
  };
}

// Names the one callback told that no unsaved text is left (a save answered, for one).
export function onNothingUnsaved(callback: () => void): void {
  released = callback;
}

// Before a full load that must not be cancelled: the user has already answered, and after a logout
// a page kept open would show a customer's data with no session.
export function dropUnloadWarning(): void {
  window.removeEventListener("beforeunload", warn);
}

// Marks the calling screen as holding unsaved typed text for as long as `unsaved` is true.
export function useUnsavedText(unsaved: boolean): void {
  useEffect(() => (unsaved ? hold() : undefined), [unsaved]);
}

// Lets the next leave through unasked: the user has answered, or the browser leaves no choice.
export function waiveNextLeave(): void {
  waived = true;
}

// Whether a leave happening now has to be asked about; uses up a waiver.
export function mustAsk(): boolean {
  const ask = holders.size > 0 && !waived;
  waived = false;
  return ask;
}
