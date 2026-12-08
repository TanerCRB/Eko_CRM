import { screen, within } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { pageNavigation } from "../../../src/api/navigation";
import { LINK_COMPLETE_URL, linkState, openApp } from "../../support/calendar-link-http";

// EKO-5-01 K-06 and the K-01 "consent refused" edge, QA addition: a callback that carries
// `error` sends no completion even when a `code` and a `state` stand beside it. The existing
// consent-refused case carries no `code`, so the empty-value check alone refused it, and QA's
// mutation that dropped the `error` check survived it. Here the two cases differ in one element,
// the `error` parameter. Marker values only (ADR-0005).

const CALLBACK = "/google-link/callback";
const CODE = "code-marker-qa-501";
const STATE = "state-marker-qa-501";
const DID_NOT_HAPPEN = "Nie połączono Kalendarza Google.";
const DONE = "Kalendarz Google został połączony.";

let close: (() => void) | undefined;

beforeAll(async () => {
  await import("../../../src/features/KalendarzGoogle");
});

beforeEach(() => {
  vi.spyOn(pageNavigation, "assign").mockImplementation(() => undefined);
});

afterEach(() => {
  close?.();
  close = undefined;
  document.body.innerHTML = "";
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

function open(href: string) {
  const app = openApp(href, linkState("not_linked"), {
    routes: { [`POST ${LINK_COMPLETE_URL}`]: linkState("linked") },
  });
  close = app.unmount;
  return app;
}

function completions(calls: ReturnType<typeof openApp>["calls"]) {
  return calls.filter((call) => call.method === "POST" && call.url === LINK_COMPLETE_URL);
}

describe("QA K-06: an error on the callback wins over a code and state beside it", () => {
  it("with error, code and state: no completion is sent and the failure is shown", async () => {
    const { calls } = open(`${CALLBACK}?error=access_denied&code=${CODE}&state=${STATE}`);

    await screen.findByRole("heading", { level: 1, name: "Kalendarz Google" });
    const main = screen.getByRole("main");
    expect(await within(main).findByText(DID_NOT_HAPPEN)).toBeVisible();
    expect(completions(calls)).toEqual([]);
    expect(window.location.search).toBe("");
  });

  it("contrast: the same callback without error sends one completion", async () => {
    const { calls } = open(`${CALLBACK}?code=${CODE}&state=${STATE}`);

    expect(await screen.findByText(DONE)).toBeVisible();
    expect(completions(calls).map((call) => call.body)).toEqual([{ code: CODE, state: STATE }]);
    expect(window.location.search).toBe("");
  });
});
