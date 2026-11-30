import { createContext, useContext, useState, type ReactNode } from "react";
import type { Visit } from "../../api/visits";
import { offers, type VisitAction } from "./offers";

interface Refusal {
  visitId: string;
  action: VisitAction;
  text: string;
}

// Sets the refusal a visit's change was answered with, or clears that visit's refusal (`null`).
type Report = (visitId: string, refusal: { action: VisitAction; text: string } | null) => void;

const RefusalContext = createContext<Report | null>(null);

interface RefusalScopeProps {
  // The visits the screen lists right now, `null` while it lists none (loading or failed).
  visits: readonly Visit[] | null;
  children: ReactNode;
}

// G-2 A: a refusal that read the lists again stays in its dialog while the listed visit still
// offers that action; once it does not (Held, Cancelled, gone, or the re-read failed), the dialog
// is no longer shown and the text is shown here instead. Held above the rows, so it survives a row
// that unmounts or moves (My day's next-visit card turning into an agenda row). Screen state only.
export function RefusalScope({ visits, children }: RefusalScopeProps) {
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const report: Report = (visitId, next) => {
    setRefusal((current) => {
      if (next !== null) {
        return { visitId, ...next };
      }
      return current?.visitId === visitId ? null : current;
    });
  };
  const inDialog =
    refusal !== null &&
    visits !== null &&
    visits.some((visit) => visit.id === refusal.visitId && offers(visit, refusal.action));

  return (
    <RefusalContext value={report}>
      {refusal === null || inDialog ? null : (
        <p role="alert" className="form-alert">
          {refusal.text}
        </p>
      )}
      {children}
    </RefusalContext>
  );
}

export function useRefusalReport(): Report {
  const report = useContext(RefusalContext);
  if (report === null) {
    throw new Error("visit actions are rendered outside a RefusalScope");
  }
  return report;
}
