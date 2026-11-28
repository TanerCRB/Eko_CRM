import { useId } from "react";
import type { LikelyDuplicate } from "../../api/customers";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { holdsManager, useSession } from "../session/sessionContext";
import { customerPath } from "./paths";

type MatchRule = LikelyDuplicate["matched"][number];

function ruleLabel(rule: MatchRule): string {
  switch (rule) {
    case "phone":
      return messages.customer.samePhone;
    case "email":
      return messages.customer.sameEmail;
    case "name_and_town":
      return messages.customer.sameNameAndTown;
  }
}

interface DuplicateWarningProps {
  // The save's answer, already read by the contracts layer: only customer ids reach a link.
  entries: readonly LikelyDuplicate[];
}

// EKO-3-09 K-07: the session's roles pick only which G-6 sentence is shown; every link is one
// entry of the answer, so a session's roles can neither add nor hide one.
export function DuplicateWarning({ entries }: DuplicateWarningProps) {
  const sentenceId = useId();
  const sentence = holdsManager(useSession())
    ? messages.customer.duplicateWarningManager
    : messages.customer.duplicateWarningRep;
  return (
    <section className="duplicate-warning" aria-labelledby={sentenceId}>
      <p id={sentenceId}>{sentence}</p>
      {entries.length === 0 ? null : (
        <ul>
          {entries.map((entry, position) => {
            const href = customerPath(entry.customer_id);
            return (
              <li key={entry.customer_id}>
                <a
                  className="text-link"
                  href={href}
                  onClick={(event) => {
                    followLink(event, href);
                  }}
                >
                  {messages.customer.openDuplicate(position + 1, entry.matched.map(ruleLabel))}
                </a>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
