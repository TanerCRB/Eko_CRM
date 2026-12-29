import type { Visit } from "../../api/visits";
import { StatusBadge, type VisitState } from "../../components/StatusBadge";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { formatInstantTime } from "../../time/warsaw";
import { customerLabel } from "./customerLabel";
import { visitPath } from "./paths";
import { VisitActions } from "./VisitActions";
import { useVisitChanges } from "./visitChanges";
import "../../styles/visits.css";

// The visit's own address when it has one, else the customer's current address (VIS-3, G-8 A).
export function shownAddress(visit: Visit): string {
  if (visit.own_address !== null) {
    return visit.own_address;
  }
  if (visit.customer.name === null) {
    return messages.visit.addressWithheld;
  }
  const { street, postal_code, town } = visit.customer;
  const place = [postal_code, town].filter((part) => part !== null && part !== "").join(" ");
  const parts = [street ?? "", place].filter((part) => part !== "");
  return parts.length === 0 ? messages.visit.noAddress : parts.join(", ");
}

export function timeRange(visit: Visit): string {
  return messages.visit.timeRange(
    formatInstantTime(visit.starts_at),
    formatInstantTime(visit.ends_at),
  );
}

// The server's state as the P2 badge names it: Awaiting decision is the existing "decision" badge.
function badgeOf(state: Visit["state"]): VisitState {
  return state === "awaiting_decision" ? "decision" : state;
}

// The P2 Moved mark: a flag beside the state, never a state of its own (glossary "Moved").
export function VisitFlags({ visit }: { visit: Visit }) {
  return (
    <div className="visit-flags">
      <StatusBadge state={badgeOf(visit.state)} />
      {visit.moved ? <StatusBadge state="moved" presentation="flag" /> : null}
    </div>
  );
}

// The way to one visit's own view, where its notes are (EKO-4-03); offered in every state, since a
// Cancelled visit's notes stay and take new ones (VIS-12, K-07). A link, not an action on the visit.
export function OpenVisitLink({ visit }: { visit: Visit }) {
  const path = visitPath(visit.id);
  const changes = useVisitChanges();
  return (
    <a
      ref={changes.opener(visit.id, "open")}
      className="text-link"
      href={path}
      aria-label={messages.visit.actionOn(messages.visit.open, customerLabel(visit), timeRange(visit))}
      onClick={(event) => {
        followLink(event, path);
      }}
    >
      {messages.visit.open}
    </a>
  );
}

interface VisitItemProps {
  visit: Visit;
  // The heading level of the customer name, one below the list's own heading.
  level?: 3 | 4;
  onChanged: () => void;
}

// The P2 AgendaRow: Warsaw times, the customer, the address shown, the server's state and flag,
// and what the visit offers.
export function VisitItem({ visit, level = 3, onChanged }: VisitItemProps) {
  const Heading = level === 3 ? "h3" : "h4";
  return (
    <li className={`agenda-row is-${visit.state}`}>
      <p className="agenda-time">{timeRange(visit)}</p>
      <div className="agenda-detail">
        <Heading>{customerLabel(visit)}</Heading>
        <p>{shownAddress(visit)}</p>
        <VisitFlags visit={visit} />
        <OpenVisitLink visit={visit} />
        <VisitActions visit={visit} onChanged={onChanged} />
      </div>
    </li>
  );
}
