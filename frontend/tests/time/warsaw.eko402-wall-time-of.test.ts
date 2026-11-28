import { describe, expect, it } from "vitest";
import { warsawDateOf, warsawTimeOf } from "../../src/time/warsaw";
import { inDeviceZone } from "../support/zone";

// EKO-4-02 K-07: the move dialog starts from the visit's stored times written back as the Warsaw
// date and `HH:MM` the plan form takes, read in Warsaw whatever the device's zone (New York here),
// across midnight and both DST changes, with Latin digits whatever the browser's locale.
inDeviceZone();

describe("K-07: an instant written back as the Warsaw wall time a form takes", () => {
  it.each([
    // 00:30 Warsaw on the 25-hour day is still 24 October in New York.
    ["2026-10-24T22:30:00Z", "2026-10-25", "00:30"],
    // The repeated hour: the first 02:30 (CEST) and the second (CET).
    ["2026-10-25T00:30:00Z", "2026-10-25", "02:30"],
    ["2026-10-25T01:30:00Z", "2026-10-25", "02:30"],
    // After the spring change, 03:30 CEST.
    ["2026-03-29T01:30:00Z", "2026-03-29", "03:30"],
    ["2026-12-31T23:05:00Z", "2027-01-01", "00:05"],
  ])("%s is %s %s", (instant, date, time) => {
    expect(warsawDateOf(instant)).toBe(date);
    expect(warsawTimeOf(instant)).toBe(time);
  });
});
