import { describe, expect, it } from "vitest";
import html from "../index.html?raw";

// EKO-5-01 K-06: the provider's redirect lands on this page with `code` and `state` in the query.
// Until the script replaces the location, every request the page makes (its own assets included)
// would carry that URL as Referer; the page forbids sending any.
describe("index.html (EKO-5-01 K-06: no Referer leaves the callback page)", () => {
  const page = new DOMParser().parseFromString(html, "text/html");

  it("declares one referrer policy, no-referrer, in the head", () => {
    const policies = Array.from(page.querySelectorAll('meta[name="referrer"]'));
    expect(policies.map((meta) => [meta.parentElement?.tagName, meta.getAttribute("content")])).toEqual([
      ["HEAD", "no-referrer"],
    ]);
  });

  it("the policy comes before the first script or stylesheet the page loads", () => {
    const ordered = Array.from(page.head.querySelectorAll('meta[name="referrer"], script, link'));
    expect(ordered[0]?.getAttribute("name")).toBe("referrer");
  });
});
