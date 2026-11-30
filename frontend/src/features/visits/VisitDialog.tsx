import { useEffect, useId, useRef, type ReactNode } from "react";
import "../../styles/components.css";

interface VisitDialogProps {
  title: string;
  // The customer's name, as text: markup in it is never rendered.
  subtitle: string;
  onClose: () => void;
  // Where focus goes when the dialog closes; `null` falls back to the opener if it is still shown.
  focusAfter?: () => HTMLElement | null;
  children: ReactNode;
}

// The modal the visit changes open in: open while mounted, Escape closes it, its heading takes
// focus whenever the title changes (a new step), and focus goes to `focusAfter` or back to the opener
// when it closes.
export function VisitDialog({ title, subtitle, onClose, focusAfter, children }: VisitDialogProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const focusAfterRef = useRef(focusAfter);

  useEffect(() => {
    focusAfterRef.current = focusAfter;
  });

  useEffect(() => {
    const dialog = dialogRef.current;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    if (dialog !== null && !dialog.open) {
      dialog.showModal();
    }
    return () => {
      if (dialog?.open === true) {
        dialog.close();
      }
      const target = focusAfterRef.current?.() ?? (opener?.isConnected === true ? opener : null);
      target?.focus();
    };
  }, []);

  useEffect(() => {
    headingRef.current?.focus();
  }, [title]);

  return (
    <dialog
      ref={dialogRef}
      className="confirm-dialog visit-dialog"
      aria-labelledby={titleId}
      aria-modal="true"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
    >
      <div className="dialog-header">
        <h2 id={titleId} ref={headingRef} tabIndex={-1}>
          {title}
        </h2>
        <p className="dialog-subtitle">{subtitle}</p>
      </div>
      {children}
    </dialog>
  );
}
