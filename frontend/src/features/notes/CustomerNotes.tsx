import { useId, useState } from "react";
import { Button } from "../../components/Button";
import { messages } from "../../i18n/pl";
import { NotesSection } from "./NotesSection";

// The customer view's notes: its visit notes and its customer-level notes (G-1 A, G-2 A), read
// only when asked for (A-F02), with the customer-level add form for every caller who can read the
// customer (a rep its own, the manager any; NOT-2), which the server decides on every add.
// `actionsRevision` passes on the screen's word that the notes' actions changed (EKO-4-06 R-01).
// Once shown, the notes are only hidden, by their own button or by the screen (`hidden`), so typed
// text stays (EKO-4-13); showing them again reads them again.
export function CustomerNotes({
  customerId,
  actionsRevision,
  hidden,
}: {
  customerId: string;
  actionsRevision: number;
  hidden: boolean;
}) {
  const [shown, setShown] = useState(false);
  const [showings, setShowings] = useState(0);
  const regionId = useId();
  return (
    <div className="customer-notes" hidden={hidden}>
      <Button
        label={shown ? messages.note.hide : messages.note.show}
        aria-expanded={shown}
        aria-controls={regionId}
        onClick={() => {
          if (!shown) {
            setShowings((count) => count + 1);
          }
          setShown(!shown);
        }}
      />
      <div id={regionId} hidden={!shown}>
        {showings > 0 ? (
          <NotesSection
            owner={{ kind: "customer", customerId }}
            canAdd
            actionsRevision={actionsRevision}
            showing={showings}
          />
        ) : null}
      </div>
    </div>
  );
}
