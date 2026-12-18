"""EKO-2-03: what the browser walk reads from a rendered login page, and the masked capture.

- `observe` reads one page's frame: the panel, the form column, the mark, the wordmark, the
  claim, the lead, the heading (markup and rendered), the hidden header text, the theme's
  computed colours and the horizontal scroll, all from the running page.
- `frame_findings` and the layout findings turn one observation into named failures.
- `MaskedCapture.shoot` (K-06) refuses to write a screenshot while any secret-bearing element
  (the enrolment QR code or the manual-entry secret) is visible and not covered by a non-empty
  mask; a mask locator that matches nothing stops the capture.
"""

import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import Locator, Page

from tests.support import eko203_theme as t3

FOREST = "rgb(36, 75, 59)"
# Every element that would carry the OTP secret on an enrolment page.
SECRET_ELEMENTS = "#kc-totp-secret-qr-code, #kc-totp-secret-key, img[src^='data:image']"
WIDTHS = (1280, 390)

OBSERVE = """
() => {
  const box = (e) => {
    if (!e) return null;
    const b = e.getBoundingClientRect();
    return {left: b.left, top: b.top, right: b.right, bottom: b.bottom,
            width: b.width, height: b.height};
  };
  const header = document.querySelector('#kc-header');
  const main = document.querySelector('.pf-v5-c-login__main');
  const wrapper = document.querySelector('#kc-header-wrapper');
  const title = document.querySelector('#kc-page-title');
  const mainHeader = document.querySelector('.pf-v5-c-login__main-header');
  const field = document.querySelector('#username');
  const fieldBox = field ? field.closest('.pf-v5-c-form-control') : null;
  const submit = document.querySelector('#kc-login, #kc-form-login [type=submit]');
  const pseudo = (e, which) => {
    if (!e) return null;
    const s = getComputedStyle(e, which);
    return {content: s.content, display: s.display, visibility: s.visibility,
            position: s.position, width: s.width, height: s.height,
            backgroundImage: s.backgroundImage, color: s.color};
  };
  let hiddenText = null;
  if (wrapper) {
    const node = [...wrapper.childNodes].find(
      (n) => n.nodeType === 3 && n.textContent.trim());
    if (node) {
      const range = document.createRange();
      range.selectNodeContents(node);
      const r = range.getBoundingClientRect();
      hiddenText = {text: node.textContent.trim(), width: r.width, height: r.height};
    }
  }
  const style = (selector, names) => {
    const e = document.querySelector(selector);
    if (!e) return null;
    const s = getComputedStyle(e);
    return Object.fromEntries(names.map((n) => [n, s.getPropertyValue(n)]));
  };
  // QA (EKO-2-03): every string a stylesheet generates anywhere on the page, so a heading, a
  // lead or a reset text delivered by CSS on any element is seen (markup text is not enough).
  const generated = [];
  for (const e of document.querySelectorAll('body, body *')) {
    for (const which of ['::before', '::after']) {
      const c = getComputedStyle(e, which).content;
      if (c && c.startsWith('"') && !c.startsWith('""')) generated.push(c);
    }
  }
  // QA (EKO-2-03, K-03 G-6 A): the painted colours of every rendered element, so a dark value
  // reaching any element (not only the dozen the `colours` map samples) differs from light.
  const palette = [];
  for (const e of document.querySelectorAll('body, body *')) {
    const r = e.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const s = getComputedStyle(e);
    palette.push([e.tagName, e.id, s.color, s.backgroundColor, s.borderTopColor,
                  s.borderBottomColor, s.outlineColor, s.fill].join('|'));
  }
  return {
    palette: palette,
    generated: generated,
    pageId: document.body.dataset.pageId,
    viewport: window.innerWidth,
    scrollWidth: document.documentElement.scrollWidth,
    header: box(header), main: box(main), wrapper: box(wrapper),
    headerOverflow: header ? header.scrollWidth - header.clientWidth : null,
    field: box(fieldBox), submit: box(submit),
    mark: pseudo(header, '::before'), claim: pseudo(header, '::after'),
    wordmarkBefore: pseudo(wrapper, '::before'), wordmarkAfter: pseudo(wrapper, '::after'),
    lead: pseudo(mainHeader, '::after'),
    titleBefore: pseudo(title, '::before'), titleAfter: pseudo(title, '::after'),
    headingMarkup: title ? title.textContent.replace(/\\s+/g, ' ').trim() : null,
    headingShown: title ? title.innerText.replace(/\\s+/g, ' ').trim() : null,
    hiddenText: hiddenText,
    colours: {
      html: style('html', ['color-scheme']),
      body: style('body', ['background-color', 'color']),
      container: style('.pf-v5-c-login__container', ['background-color', 'border-top-color']),
      header: style('#kc-header', ['background-color', 'color']),
      main: style('.pf-v5-c-login__main', ['background-color']),
      title: style('#kc-page-title', ['color']),
      label: style('.pf-v5-c-form__label-text', ['color']),
      field: style('.pf-v5-c-form-control', ['background-color', 'border-top-color', 'color']),
      input: style('.pf-v5-c-form-control > input', ['color', 'background-color']),
      primary: style('.pf-v5-c-button.pf-m-primary', ['background-color', 'color']),
      reveal: style('.pf-v5-c-button.pf-m-control', ['color', 'background-color']),
      alert: style('.pf-v5-c-alert', ['background-color', 'color']),
      error: style('.kc-feedback-text', ['color']),
    },
  };
}
"""


def observe(page: Page) -> dict[str, Any]:
    observed: dict[str, Any] = page.evaluate(OBSERVE)
    return observed


def css_string(content: str | None) -> str | None:
    """The first string of a computed `content` value, or None for none/normal."""
    if not content or content in ("none", "normal") or not content.startswith('"'):
        return None
    end = content.index('"', 1)
    return unicodedata.normalize("NFC", content[1:end])


def frame_findings(state: str, seen: dict[str, Any]) -> list[str]:
    """The P2 frame is present: the forest panel with the mark and wordmark beside the form."""
    problems: list[str] = []
    if seen["header"] is None or seen["main"] is None:
        return [f"{state}: no panel or form column"]
    colours = seen["colours"]
    if colours["header"] is None or colours["header"]["background-color"] != FOREST:
        problems.append(f"{state}: the panel is not the P2 forest panel")
    mark = seen["mark"]
    if mark is None or mark["display"] == "none" or "mark.png" not in mark["backgroundImage"]:
        problems.append(f"{state}: the P2 mark is not shown")
    if (
        css_string(seen["wordmarkBefore"]["content"]) != "eko"
        or css_string(seen["wordmarkAfter"]["content"]) != "crm"
    ):
        problems.append(f"{state}: the wordmark is not shown")
    wrapper, header = seen["wrapper"], seen["header"]
    if wrapper is None or wrapper["width"] <= 0 or not inside(wrapper, header):
        problems.append(f"{state}: the wordmark does not lie inside the panel")
    if seen["scrollWidth"] > seen["viewport"]:
        problems.append(f"{state}: the page scrolls horizontally")
    if seen["headerOverflow"] is not None and seen["headerOverflow"] > 1:
        problems.append(f"{state}: the panel's content overflows it")
    return problems


def inside(inner: dict[str, float], outer: dict[str, float], slack: float = 1.0) -> bool:
    return (
        inner["left"] >= outer["left"] - slack
        and inner["right"] <= outer["right"] + slack
        and inner["top"] >= outer["top"] - slack
        and inner["bottom"] <= outer["bottom"] + slack
    )


def claim_shown(seen: dict[str, Any]) -> bool:
    claim = seen["claim"]
    return (
        claim is not None
        and claim["display"] != "none"
        and claim["visibility"] == "visible"
        and css_string(claim["content"]) == t3.CLAIM
    )


def wide_findings(state: str, seen: dict[str, Any]) -> list[str]:
    """K-03 at a wide viewport: panel left of the form column, overlapping it vertically."""
    problems = frame_findings(state, seen)
    header, main = seen["header"], seen["main"]
    if header is None or main is None:
        return problems
    if not header["right"] <= main["left"] + 1:
        problems.append(f"{state}: the panel is not left of the form column")
    if not (header["top"] < main["bottom"] and main["top"] < header["bottom"]):
        problems.append(f"{state}: the panel does not overlap the form column vertically")
    if not claim_shown(seen):
        problems.append(f"{state}: the claim is not visible")
    return problems


def narrow_findings(state: str, seen: dict[str, Any]) -> list[str]:
    """K-03 at a narrow viewport: the panel is a band above the form column, no claim."""
    problems = frame_findings(state, seen)
    header, main = seen["header"], seen["main"]
    if header is None or main is None:
        return problems
    if not header["bottom"] <= main["top"] + 1:
        problems.append(f"{state}: the panel is not above the form column")
    if abs(header["width"] - main["width"]) > 1 or abs(header["left"] - main["left"]) > 1:
        problems.append(f"{state}: the panel does not span the form column's width")
    if claim_shown(seen):
        problems.append(f"{state}: the claim is visible at the narrow width")
    return problems


def button_findings(state: str, seen: dict[str, Any]) -> list[str]:
    field_box, submit = seen["field"], seen["submit"]
    if field_box is None or submit is None:
        return [f"{state}: no field or submit button"]
    if abs(field_box["width"] - submit["width"]) > 1:
        return [f"{state}: submit {submit['width']}px wide, fields {field_box['width']}px"]
    return []


def heading_findings(state: str, seen: dict[str, Any], expected: str) -> list[str]:
    problems: list[str] = []
    shown = unicodedata.normalize("NFC", seen["headingShown"] or "")
    markup = unicodedata.normalize("NFC", seen["headingMarkup"] or "")
    if markup != expected:
        problems.append(f"{state}: heading {markup!r}, expected {expected!r}")
    if shown != markup:
        problems.append(f"{state}: the heading shown {shown!r} differs from the markup")
    for side in ("titleBefore", "titleAfter"):
        if css_string(seen[side]["content"]) is not None:
            problems.append(f"{state}: the heading carries generated text")
    return problems


def generated_texts(seen: dict[str, Any]) -> list[str]:
    """QA: the first string of every generated `content` on the page, NFC."""
    return [text for text in (css_string(c) for c in seen["generated"]) if text]


def lead(seen: dict[str, Any]) -> str | None:
    return css_string(seen["lead"]["content"]) if seen["lead"] else None


DARK_CLASS = "pf-v5-theme-dark"


def dark_and_light(page: Page) -> tuple[list[str], list[str]]:
    """R-01 (G-6 A): the page's painted palette under the light scheme and, on the same page
    and flow state, under a dark operating-system scheme (the parent's own script switches
    `<html>` to PatternFly's dark class); the light scheme is restored afterwards."""
    light: list[str] = observe(page)["palette"]
    page.emulate_media(color_scheme="dark")
    page.wait_for_function(f"document.documentElement.classList.contains('{DARK_CLASS}')")
    dark: list[str] = observe(page)["palette"]
    page.emulate_media(color_scheme="light")
    page.wait_for_function(f"!document.documentElement.classList.contains('{DARK_CLASS}')")
    return light, dark


CLEARANCE = """
(id) => {
  const input = document.getElementById(id);
  if (!input) return null;
  const group = input.closest('.pf-v5-c-input-group');
  const r = input.getBoundingClientRect();
  const s = getComputedStyle(input);
  const textRight = r.right - parseFloat(s.paddingRight) - parseFloat(s.borderRightWidth);
  const rect = (e) => {
    const b = e.getBoundingClientRect();
    return {left: b.left, right: b.right, top: b.top, bottom: b.bottom, width: b.width};
  };
  const controls = group
    ? [...group.querySelectorAll('.pf-v5-c-input-group__item:not(.pf-m-fill) button')]
        .filter((e) => e.getBoundingClientRect().width > 0).map(rect)
    : [];
  const field = input.closest('.pf-v5-c-form-control');
  const utilities = field
    ? [...field.querySelectorAll('.pf-v5-c-form-control__utilities')]
        .filter((e) => e.getBoundingClientRect().width > 0).map(rect)
    : [];
  return {textRight: textRight, controls: controls, utilities: utilities};
}
"""


def clearance_findings(state: str, page: Page, input_id: str) -> list[str]:
    """R-04: the input's text area and the field's status icon end before the in-field
    control (reveal or restart button) of the same input group begins."""
    seen: dict[str, Any] | None = page.evaluate(CLEARANCE, input_id)
    if seen is None:
        return [f"{state}: no #{input_id}"]
    if not seen["controls"]:
        return [f"{state}: #{input_id} has no in-field control"]
    problems: list[str] = []
    for control in seen["controls"]:
        if seen["textRight"] > control["left"] + 0.5:
            problems.append(f"{state}: #{input_id} text runs under its control")
        for icon in seen["utilities"]:
            if icon["right"] > control["left"] + 0.5 and icon["left"] < control["right"]:
                problems.append(f"{state}: #{input_id} status icon under its control")
    return problems


@dataclass
class MaskedCapture:
    """Screenshots at both widths; refuses any page that shows an unmasked secret."""

    directory: Path
    written: list[Path] = field(default_factory=list)

    def check_masks(self, page: Page, masks: list[Locator]) -> None:
        boxes = []
        for mask in masks:
            count = mask.count()
            if count == 0:
                raise AssertionError("a screenshot mask matches no element: capture stopped")
            for index in range(count):
                box = mask.nth(index).bounding_box()
                if box is None:
                    raise AssertionError("a mask element is not rendered: capture stopped")
                boxes.append(box)
        secrets = page.locator(SECRET_ELEMENTS)
        for index in range(secrets.count()):
            element = secrets.nth(index)
            if not element.is_visible():
                continue
            box = element.bounding_box()
            assert box is not None
            covered = any(
                box["x"] >= m["x"] - 0.5
                and box["y"] >= m["y"] - 0.5
                and box["x"] + box["width"] <= m["x"] + m["width"] + 0.5
                and box["y"] + box["height"] <= m["y"] + m["height"] + 0.5
                for m in boxes
            )
            if not covered:
                raise AssertionError("a secret-bearing element is not masked: capture stopped")

    def shoot(self, state: str, page: Page, masks: list[Locator] | None = None) -> list[Path]:
        size = page.viewport_size
        paths = []
        try:
            for width in WIDTHS:
                page.set_viewport_size({"width": width, "height": 900 if width > 760 else 844})
                self.check_masks(page, masks or [])
                path = self.directory / f"{state}-{width}.png"
                page.screenshot(path=str(path), full_page=True, mask=masks or [])
                paths.append(path)
        finally:
            if size is not None:
                page.set_viewport_size(size)
        self.written.extend(paths)
        return paths
