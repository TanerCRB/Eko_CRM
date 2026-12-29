import { useId, useRef, useState } from "react";
import type { Visit } from "../../api/visits";
import fieldLines from "../../assets/field-lines.svg";
import { DateStrip } from "../../components/DateStrip";
import { EmptyState } from "../../components/EmptyState";
import { messages } from "../../i18n/pl";
import { followLink } from "../../routing/location";
import { useWarsawToday } from "../../time/useWarsawToday";
import {
  dayOfMonth,
  formatDate,
  formatInstant,
  formatShortWeekday,
  formatWeekday,
  nextDays,
  warsawDateOf,
} from "../../time/warsaw";
import { FollowUpColumn } from "../actions/FollowUpColumn";
import { useCalendarRead } from "../calendar/useCalendarRead";
import { useReminders } from "../actions/remindersContext";
import { holdsRepAndManager, useSession } from "../session/sessionContext";
import { customerLabel } from "./customerLabel";
import { LoadFailed } from "./LoadFailed";
import { VISITS_PATH } from "./paths";
import { PlanLink } from "./PlanLink";
import { RefusalScope } from "./RefusalScope";
import { useAfterDecision } from "./decisionContext";
import { useVisitEnd } from "./useVisitEnd";
import { useVisits } from "./useVisits";
import { VisitActions } from "./VisitActions";
import { OpenVisitLink, shownAddress, timeRange, VisitFlags, VisitItem } from "./VisitItem";

const STRIP_DAYS = 5;
// One value, so a day with nothing listed is the same list on every render.
const NO_VISITS: readonly Visit[] = [];

interface MyDayProps {
  // The visit the plan form just created, in memory only: it is announced and its day selected.
  planned: Visit | null;
}

function dayLabel(date: string): string {
  return messages.visit.dayLabel(formatWeekday(date), formatDate(date));
}

function NextVisit({ visit, onChanged }: { visit: Visit; onChanged: () => void }) {
  const labelId = useId();
  return (
    <article className="next-visit" aria-labelledby={labelId}>
      {/* EKO-4-10 K-03: P2's field-lines motif, decorative; a bundled same-origin file. */}
      <img className="next-visit-flourish" src={fieldLines} alt="" />
      <p id={labelId} className="next-label">
        {messages.visit.next}
      </p>
      <h3>{customerLabel(visit)}</h3>
      <p className="next-time">{timeRange(visit)}</p>
      <p className="address">{shownAddress(visit)}</p>
      <VisitFlags visit={visit} />
      <OpenVisitLink visit={visit} />
      <VisitActions visit={visit} onChanged={onChanged} />
    </article>
  );
}

// My day (K-06): today and the next four Warsaw dates with their counts, the next visit of today
// as the server answers its state, and the selected day's agenda. "Today" comes from warsaw.ts and
// rolls over at Warsaw midnight; the selected day lives in memory, never in the location.
export function MyDay({ planned }: MyDayProps) {
  const today = useWarsawToday();
  const days = nextDays(today, STRIP_DAYS);
  const [chosen, setChosen] = useState<string | null>(() =>
    planned === null ? null : warsawDateOf(planned.starts_at),
  );
  // A chosen day that has left the strip (after midnight) falls back to today.
  const selected = chosen !== null && days.includes(chosen) ? chosen : today;
  // My day is the caller's own day: a rep who also manages would otherwise see every rep's (#276).
  const own = holdsRepAndManager(useSession());
  const strip = useVisits({ first: today, last: days[days.length - 1] ?? today, own });
  const day = useVisits({ first: selected, last: selected, own });
  const sectionId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  // G-5 A: a session that reads no reminders (administrator-only) gets no second column and
  // the agenda stands alone.
  const reminders = useReminders();

  // G-5 A: a Cancelled visit stays in the agenda but is not counted in the strip.
  const counts = new Map<string, number>();
  if (strip.state.kind === "listed") {
    for (const visit of strip.state.visits) {
      if (visit.state === "cancelled") {
        continue;
      }
      const date = warsawDateOf(visit.starts_at);
      counts.set(date, (counts.get(date) ?? 0) + 1);
    }
  }

  const isToday = selected === today;
  const visits = day.state.kind === "listed" ? day.state.visits : NO_VISITS;
  const next = isToday ? visits.find((visit) => visit.state === "planned") : undefined;
  const agenda = visits.filter((visit) => visit !== next);
  // A change can move a visit to another day or out of the count: both reads are taken again.
  const reread = () => {
    day.retry();
    strip.retry();
  };
  // A completed page-open read may have moved a visit to another day too (EKO-5-03 K-06).
  useCalendarRead(reread);
  // So does a decision taken in the shell's prompt (R-02 of EKO-5-04).
  useAfterDecision(reread);
  // A visit that ended while shown is Held by now (#275); the counts do not depend on it.
  useVisitEnd(visits, day.follow);

  return (
    <>
      <div className="page-heading">
        <h1>{messages.myDay}</h1>
        <p>{dayLabel(selected)}</p>
      </div>
      <p>
        <PlanLink />
      </p>
      {planned === null ? null : (
        <p role="status" className="notice">
          {messages.visit.plannedNotice(customerLabel(planned), formatInstant(planned.starts_at))}
        </p>
      )}
      <DateStrip
        label={messages.visit.chooseDay}
        selected={selected}
        onSelect={setChosen}
        days={days.map((date) => ({
          date,
          label: dayLabel(date),
          weekday: formatShortWeekday(date),
          dayOfMonth: dayOfMonth(date),
          count: strip.state.kind === "listed" ? messages.visit.count(counts.get(date) ?? 0) : null,
          visits: strip.state.kind === "listed" ? (counts.get(date) ?? 0) : null,
        }))}
      />
      {strip.state.kind === "failed" ? (
        <p role="alert" className="form-alert">
          {messages.visit.countsFailed}
        </p>
      ) : null}
      <div className={reminders === null ? undefined : "my-day-columns"}>
        <section aria-labelledby={sectionId}>
          <h2 id={sectionId} ref={headingRef} tabIndex={-1}>
            {isToday ? messages.visit.todayVisits : messages.visit.dayVisits}
          </h2>
          {/* Keyed by the day: a refusal shown outside its dialog belongs to the day it was made on. */}
          <RefusalScope
            key={selected}
            visits={day.state.kind === "listed" ? visits : null}
            landing={headingRef}
          >
            {day.state.kind === "loading" ? <p role="status">{messages.loading}</p> : null}
            {day.state.kind === "failed" ? (
              <LoadFailed onRetry={reread} />
            ) : null}
            {day.state.kind === "listed" && visits.length === 0 ? (
              <EmptyState
                title={messages.visit.emptyTitle}
                explanation={messages.visit.emptyExplanation}
                action={<PlanLink />}
              />
            ) : null}
            {next === undefined ? null : (
              // Keyed by the visit, so a re-read that makes another visit the next one starts a new card.
              <NextVisit key={next.id} visit={next} onChanged={reread} />
            )}
            {agenda.length === 0 ? null : (
              <ol className="agenda" aria-label={messages.visit.agenda}>
                {agenda.map((visit) => (
                  <VisitItem key={visit.id} visit={visit} onChanged={reread} />
                ))}
              </ol>
            )}
          </RefusalScope>
          <p className="eyeline">{messages.visit.heldAutomatically}</p>
          <a
            className="text-link"
            href={VISITS_PATH}
            onClick={(event) => {
              followLink(event, VISITS_PATH);
            }}
          >
            {messages.visit.showWeek}
          </a>
        </section>
        {reminders === null ? null : <FollowUpColumn reminders={reminders} />}
      </div>
    </>
  );
}
