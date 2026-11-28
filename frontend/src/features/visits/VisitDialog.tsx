import { useEffect, useId, useRef, type ReactNode } from "react";
import "../../styles/components.css";

interface VisitDialogProps {
  title: string;
  // The customer's name, as text: markup in it is never rendered.
  subtitle: string;
  onClose: () => void;
  children: ReactNode;
}

// The modal the visit changes open in: open while mounted, Escape closes it, its heading takes
// focus whenever the title changes (a new step), and focus goes back to the opener when it closes.
export function VisitDialog({ title, subtitle, onClose, children }: VisitDialogProps) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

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
      if (opener?.isConnected === true) {
        opener.focus();
      }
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
