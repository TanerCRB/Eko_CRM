import { useId } from "react";
import "../styles/visits.css";

export interface StripDay {
  date: string;
  // The day as a screen reader names it, e.g. "niedziela, 25 października 2026".
  label: string;
  weekday: string;
  dayOfMonth: string;
  // `null` while the count is unknown (loading or failed): no number is shown then.
  count: string | null;
  // The counted visits behind `count`, `null` exactly when it is: no dot is shown then.
  visits: number | null;
}

// P2 shows at most four dots (EKO-4-10 G-2 A); the count text carries the exact number.
const MAX_DOTS = 4;
const DOT_KEYS = Array.from({ length: MAX_DOTS }, (_, index) => `dot-${String(index)}`);

interface DateStripProps {
  label: string;
  days: readonly StripDay[];
  selected: string;
  onSelect: (date: string) => void;
}

// The P2 DateStrip: one pressed button per day, its count described, never part of its name.
export function DateStrip({ label, days, selected, onSelect }: DateStripProps) {
  const baseId = useId();
  return (
    <div className="week-strip" role="group" aria-label={label}>
      {days.map((day) => {
        const countId = `${baseId}-${day.date}`;
        return (
          <button
            key={day.date}
            type="button"
            className={day.date === selected ? "day-button selected" : "day-button"}
            aria-pressed={day.date === selected}
            aria-label={day.label}
            aria-describedby={day.count === null ? undefined : countId}
            onClick={() => {
              onSelect(day.date);
            }}
          >
            <span aria-hidden="true">
              {day.weekday} <strong>{day.dayOfMonth}</strong>
            </span>
            {day.visits === null || day.visits === 0 ? null : (
              // Decorative: the described count text is what assistive technology announces.
              <span className="day-dots" aria-hidden="true">
                {DOT_KEYS.slice(0, Math.min(day.visits, MAX_DOTS)).map((key) => (
                  <span key={key} className="day-dot" />
                ))}
              </span>
            )}
            {day.count === null ? null : (
              <small id={countId} className="day-count">
                {day.count}
              </small>
            )}
          </button>
        );
      })}
    </div>
  );
}
