import { useEffect, useRef, useState } from "react";
import { readVisit } from "../../api/visits";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { formatInstantDate } from "../../time/warsaw";
import { useCalendarRead } from "../calendar/useCalendarRead";
import { NotesSection } from "../notes/NotesSection";
import { holdsRep, useSession } from "../session/sessionContext";
import { customerLabel } from "./customerLabel";
import { useAfterDecision } from "./decisionContext";
import { VISITS_PATH } from "./paths";
import { RefusalScope } from "./RefusalScope";
import { VisitActions } from "./VisitActions";
import { shownAddress, timeRange, VisitFlags } from "./VisitItem";

type ReadResult = Awaited<ReturnType<typeof readVisit>>;
type ViewState = { kind: "loading" } | ReadResult;

// One visit's own view (EKO-4-03): what the agenda row shows, what the visit offers, and its notes.
// The add form is offered on a Planned, a Held and a Cancelled visit alike, to a session holding
// `rep` (A-F01): a visit note is written only by the visit's owner (G-1 A), which the server
// decides on every add (ADR-0003-C45). The notes are read only once the visit itself was read.
// Mounted with `key={id}`, so another visit starts from a fresh state. A change answered here follows
// EKO-4-08: the RefusalScope holds its dialog and, once a re-read visit no longer offers the change
// (or the re-read failed), shows the refusal on the view; a re-read keeps the last visit shown. A
// failed re-read of a visit once found keeps its notes, with their open edits, mounted (EKO-4-09
// K-03); a 404 removes them, since the visit is no longer the caller's to read.
export function VisitView({ id }: { id: string }) {
  const [state, setState] = useState<ViewState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [found, setFound] = useState(false);
  const session = useSession();
  useCalendarRead(() => {
    setAttempt((count) => count + 1);
  });
  useAfterDecision(() => {
    setAttempt((count) => count + 1);
  });

  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let current = true;
    void readVisit(id).then((result) => {
      if (current) {
        setState(result);
        if (result.kind === "found") {
          setFound(true);
        }
      }
    });
    return () => {
      current = false;
    };
  }, [id, attempt]);

  return (
    <>
      <p>
        <a
          className="text-link"
          href={VISITS_PATH}
          onClick={(event) => {
            followLink(event, VISITS_PATH);
          }}
        >
          {messages.visit.backToVisits}
        </a>
      </p>
      <RefusalScope
        visits={state.kind === "found" ? [state.visit] : null}
        landing={headingRef}
      >
        {state.kind === "found" ? (
          <>
            <div className="page-heading">
              <h1 ref={headingRef} tabIndex={-1}>
                {customerLabel(state.visit)}
              </h1>
              <p>
                {formatInstantDate(state.visit.starts_at)}, {timeRange(state.visit)}
              </p>
            </div>
            <p className="address">{shownAddress(state.visit)}</p>
            <VisitFlags visit={state.visit} />
            <VisitActions
              visit={state.visit}
              onChanged={() => {
                setAttempt((count) => count + 1);
              }}
            />
          </>
        ) : (
          <div className="page-heading">
            <h1 ref={headingRef} tabIndex={-1}>
              {messages.visits}
            </h1>
          </div>
        )}
        {state.kind === "loading" ? <p role="status">{messages.loading}</p> : null}
        {state.kind === "notFound" ? <p role="alert">{messages.visit.notFound}</p> : null}
        {state.kind === "failed" ? <p role="alert">{messages.visit.readFailed}</p> : null}
        {state.kind === "found" || (state.kind === "failed" && found) ? (
          <NotesSection owner={{ kind: "visit", visitId: id }} canAdd={holdsRep(session)} />
        ) : null}
      </RefusalScope>
    </>
  );
}
