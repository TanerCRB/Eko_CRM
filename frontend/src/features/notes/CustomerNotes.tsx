import { useId, useState } from "react";
import { Button } from "../../components/Button";
import { messages } from "../../i18n/pl";
import { NotesSection } from "./NotesSection";

// The customer view's notes: its visit notes and its customer-level notes (G-1 A, G-2 A), read
// only when asked for (A-F02), with the customer-level add form for every caller who can read the
// customer (a rep its own, the manager any; NOT-2), which the server decides on every add.
export function CustomerNotes({ customerId }: { customerId: string }) {
  const [shown, setShown] = useState(false);
  const regionId = useId();
  return (
    <div className="customer-notes">
      <Button
        label={shown ? messages.note.hide : messages.note.show}
        aria-expanded={shown}
        aria-controls={regionId}
        onClick={() => {
          setShown((open) => !open);
        }}
      />
      <div id={regionId}>
        {shown ? <NotesSection owner={{ kind: "customer", customerId }} canAdd /> : null}
      </div>
    </div>
  );
}
