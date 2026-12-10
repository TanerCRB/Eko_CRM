import { useLayoutEffect, useRef, type KeyboardEvent, type ReactNode } from "react";
import { Icon } from "./icons";
import { IconButton } from "./IconButton";
import "../styles/components.css";

interface SideSheetProps {
  // The sheet's accessible name.
  label: string;
  closeLabel: string;
  // The close button.
  onClose: () => void;
  // Escape, or the browser's close request, while no dialog nested in the sheet is open: the
  // feature decides whether that closes an inner layer of its own or the sheet.
  onEscape: () => void;
  children: ReactNode;
}

const TAB_STOPS = "a[href], button, input, select, textarea, [tabindex]";

// jsdom has no layout; there every element counts as shown.
function shown(element: HTMLElement): boolean {
  return !("checkVisibility" in element) || element.checkVisibility();
}

// The sheet's own tab stops, in document order; those of a dialog nested in it are that dialog's.
function tabStops(sheet: HTMLDialogElement): HTMLElement[] {
  return Array.from(sheet.querySelectorAll<HTMLElement>(TAB_STOPS)).filter(
    (element) =>
      element.tabIndex >= 0 &&
      !element.matches(":disabled") &&
      !(element instanceof HTMLInputElement && element.type === "hidden") &&
      element.closest("dialog") === sheet &&
      shown(element),
  );
}

function isBefore(element: Element, other: Element): boolean {
  const position = element.compareDocumentPosition(other);
  return element !== other && (position & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
}

// A modal dialog lets Tab leave for the browser's own controls after its last stop, so the sheet
// wraps Tab and Shift+Tab itself and focus never leaves it (EKO-3-14 D-1 A, as ConfirmDialog).
function wrapTab(event: KeyboardEvent<HTMLDialogElement>, sheet: HTMLDialogElement) {
  const stops = tabStops(sheet);
  const first = stops.at(0);
  const last = stops.at(-1);
  if (first === undefined || last === undefined) {
    event.preventDefault();
    return;
  }
  const active = document.activeElement;
  const inside = active !== null && sheet.contains(active);
  if (event.shiftKey) {
    if (!inside || active === first || isBefore(active, first)) {
      event.preventDefault();
      last.focus();
    }
    return;
  }
  const pastLast = inside && active !== sheet && isBefore(last, active) && !last.contains(active);
  if (!inside || active === last || pastLast) {
    event.preventDefault();
    first.focus();
  }
}

// P2's CustomerSheet frame: a modal native dialog flush right, with a close button. Children only;
// what it shows and what Escape closes is the feature's.
export function SideSheet({ label, closeLabel, onClose, onEscape, children }: SideSheetProps) {
  const sheetRef = useRef<HTMLDialogElement>(null);

  // A layout effect, so the dialog is open before any child's mount effect moves focus into it.
  useLayoutEffect(() => {
    const sheet = sheetRef.current;
    if (sheet === null || sheet.open) {
      return;
    }
    sheet.showModal();
    if (!sheet.contains(document.activeElement)) {
      sheet.querySelector("button")?.focus();
    }
  }, []);

  const keyDown = (event: KeyboardEvent<HTMLDialogElement>) => {
    const sheet = event.currentTarget;
    const own = event.target instanceof Element && event.target.closest("dialog") === sheet;
    if (event.defaultPrevented || !own) {
      return;
    }
    if (event.key === "Escape") {
      // Handled here, so the browser sends no close request of its own.
      event.preventDefault();
      onEscape();
    } else if (event.key === "Tab") {
      wrapTab(event, sheet);
    }
  };

  return (
    <dialog
      ref={sheetRef}
      className="side-sheet"
      aria-label={label}
      aria-modal="true"
      onCancel={(event) => {
        // React passes a nested dialog's cancel up to here; only the sheet's own is the sheet's.
        if (event.target !== event.currentTarget) {
          return;
        }
        event.preventDefault();
        onEscape();
      }}
      onKeyDown={keyDown}
    >
      <div className="side-sheet-header">
        <IconButton label={closeLabel} icon={<Icon name="close" />} onClick={onClose} />
      </div>
      <div className="side-sheet-body">{children}</div>
    </dialog>
  );
}
