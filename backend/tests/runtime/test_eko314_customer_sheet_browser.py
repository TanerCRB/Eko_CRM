"""EKO-3-14: the customer side sheet and the customers table in a real browser.

One login and one scene against the development profile (`running`):
- K-01 (f)-(h): at 390x844 with the sheet closed, the "Lista klientów" region scrolls sideways
  and the page does not.
- K-02: the sheet's geometry at 1280x900, 700x900 and 390x844.
- K-04: Escape closes only the innermost layer (archive confirmation, then edit form, then sheet).
- K-05: focus containment over 30 Tab and 30 Shift+Tab presses; focus return on close.

K-06 rules for this file: the only write is one create through the "Dodaj klienta" form; the
account key is this file's own (`eko314`); every value is synthetic and no NIP is typed; the
archive is never confirmed and the edit never saved; nothing branches on the release mode.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import cast
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Locator, Page, Request, expect, sync_playwright

from tests.runtime import eko201_login as app
from tests.runtime.conftest import Started
from tests.support import eko201_keycloak as accounts

pytestmark = pytest.mark.runtime

ACCOUNT_KEY = "eko314"
ACCOUNT_USERNAME = "eko314-sheet"
# One unbroken 60-letter synthetic token (K-01 edge: a long name must not widen the page).
TOKEN = "Rzepak" * 10
CUSTOMER_NAME = f"Gospodarstwo Syntetyczne {TOKEN}"

CUSTOMERS_PATH = "/klienci"
CUSTOMER_PATH = re.compile(r"/klienci/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")

LIST = "Lista klientów"
CLOSE = "Zamknij kartę klienta"
EDIT = "Edytuj dane"
SAVE_EDIT = "Zapisz zmiany"
ARCHIVE = "Archiwizuj klienta"
ARCHIVE_CONFIRMATION = "Zarchiwizować tego klienta?"
ADD = "Dodaj klienta"
NAME_FIELD = "Nazwa klienta"
SAVE_NEW = "Zapisz klienta"
SEARCH = "Szukaj klientów"
FIND = "Znajdź klienta"

SHEET_WIDTH = 570
WIDTH_TOLERANCE = 2
EDGE_TOLERANCE = 1
FOCUS_PRESSES = 30
# A negative request check needs the page to have had the chance to send the request.
SETTLE_MS = 1_000

GEOMETRY = """(element) => {
  const box = element.getBoundingClientRect();
  return {
    left: box.left,
    right: box.right,
    width: box.width,
    radius: getComputedStyle(element).borderTopLeftRadius,
    viewport: document.documentElement.clientWidth,
  };
}"""
FOCUS = """([sheet, ...behind]) => ({
  inside: sheet.contains(document.activeElement),
  behind: behind.map((element) => element.contains(document.activeElement)),
  active: document.activeElement === null ? "none" : document.activeElement.tagName,
})"""
PAGE_WIDTH = """() => ({
  scroll: document.documentElement.scrollWidth,
  client: document.documentElement.clientWidth,
})"""


def path_of(page: Page) -> str:
    return urlsplit(page.url).path


def wait_for_path(page: Page, matches: Callable[[str], bool]) -> None:
    page.wait_for_url(lambda url: matches(urlsplit(url).path), timeout=app.BROWSER_TIMEOUT_MS)


def geometry(element: Locator) -> dict[str, float | str]:
    return cast(dict[str, float | str], element.evaluate(GEOMETRY))


def as_number(value: float | str) -> float:
    assert isinstance(value, (int, float)), value
    return float(value)


def assert_flush_right_panel(sheet: Locator, region: Locator, radius: str) -> None:
    """K-02 at 1280 and 700: a 570px panel at the viewport's right edge, the table beside it."""
    measured = geometry(sheet)
    width = as_number(measured["width"])
    right = as_number(measured["right"])
    viewport = as_number(measured["viewport"])
    assert abs(width - SHEET_WIDTH) <= WIDTH_TOLERANCE, measured
    assert abs(right - viewport) <= EDGE_TOLERANCE, measured
    assert measured["radius"] == radius, measured
    expect(region).to_be_visible()
    table = geometry(region)
    assert as_number(table["width"]) > 0, table
    assert as_number(table["left"]) < as_number(measured["left"]), (table, measured)


def assert_page_does_not_scroll_sideways(page: Page) -> None:
    widths = cast(dict[str, int], page.evaluate(PAGE_WIDTH))
    assert widths["scroll"] <= widths["client"], widths


def writes(seen: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(method, path) for method, path in seen if method not in ("GET", "HEAD", "OPTIONS")]


def test_eko314_customer_sheet_geometry_containment_nested_escape_and_focus_return(
    running: Started, chromium_executable: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    composition = running.composition
    app_host = composition.env["APP_HOST"]
    origin = app.app_origin(composition)
    # The file's own staff account; registered for this test only, so the support module and
    # every other carrier's accounts stay as they are (K-06).
    monkeypatch.setitem(accounts.ACCOUNTS, ACCOUNT_KEY, ACCOUNT_USERNAME)
    monkeypatch.setitem(accounts.ADDRESSES, ACCOUNT_KEY, f"{ACCOUNT_USERNAME}@example.org")
    username, password = app.provision_browser_account(composition, ACCOUNT_KEY)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=str(chromium_executable),
            headless=True,
            args=[app.browser_host_rules(composition)],
        )
        try:
            context = browser.new_context(
                ignore_https_errors=True, viewport={"width": 1280, "height": 900}
            )
            page = context.new_page()
            app.browser_login(page, composition, username, password)

            seen: list[tuple[str, str]] = []

            def record(request: Request) -> None:
                parts = urlsplit(request.url)
                if parts.hostname == app_host and parts.path.startswith("/api/"):
                    seen.append((request.method, parts.path))

            page.on("request", record)

            # Create the one customer this file writes, through the unchanged full-page form.
            page.goto(origin + CUSTOMERS_PATH, wait_until="networkidle")
            page.get_by_role("main").get_by_role("link", name=ADD, exact=True).click()
            wait_for_path(page, lambda path: path == f"{CUSTOMERS_PATH}/nowy")
            page.get_by_label(NAME_FIELD).fill(CUSTOMER_NAME)
            page.get_by_role("button", name=SAVE_NEW, exact=True).click()
            wait_for_path(page, lambda path: CUSTOMER_PATH.fullmatch(path) is not None)
            customer_path = path_of(page)
            assert writes(seen) == [("POST", "/api/customers")], writes(seen)

            sheet = page.get_by_role("dialog", name=CUSTOMER_NAME, exact=True)
            region = page.get_by_role("region", name=LIST, exact=True)
            table_link = region.get_by_role("link", name=CUSTOMER_NAME, exact=True)
            search = page.get_by_role("searchbox", name=SEARCH, exact=True)
            find = page.get_by_role("button", name=FIND, exact=True)

            # K-05: the create landed in the sheet; focus is inside it and stays inside it.
            expect(sheet).to_be_visible()
            assert sheet.evaluate("(element) => element.matches(':modal')"), "sheet not modal"
            expect(region).to_be_visible()
            expect(table_link).to_have_attribute("href", customer_path)
            expect(search).to_have_count(1)
            expect(find).to_have_count(1)
            handles = [locator.element_handle() for locator in (sheet, region, search, find)]
            start = cast(dict[str, object], page.evaluate(FOCUS, handles))
            assert start["inside"] is True, start
            for key in ["Tab"] * FOCUS_PRESSES + ["Shift+Tab"] * FOCUS_PRESSES:
                page.keyboard.press(key)
                focus = cast(dict[str, object], page.evaluate(FOCUS, handles))
                assert focus["inside"] is True, (key, focus)
                assert focus["behind"] == [False, False, False], (key, focus)

            # K-02 geometry, the sheet open; only the viewport width changes.
            assert_flush_right_panel(sheet, region, "16px")
            page.set_viewport_size({"width": 700, "height": 900})
            assert_flush_right_panel(sheet, region, "0px")
            page.set_viewport_size({"width": 390, "height": 844})
            narrow = geometry(sheet)
            assert (
                abs(as_number(narrow["width"]) - as_number(narrow["viewport"])) <= WIDTH_TOLERANCE
            ), narrow
            assert narrow["radius"] == "0px", narrow
            # K-01 edge: the long name in the sheet heading does not widen the page either.
            assert_page_does_not_scroll_sideways(page)
            page.set_viewport_size({"width": 1280, "height": 900})

            # K-05: the close button; the arrival was a create, so focus takes the fallback
            # rule onto the customer's table link.
            sheet.get_by_role("button", name=CLOSE, exact=True).click()
            wait_for_path(page, lambda path: path == CUSTOMERS_PATH)
            expect(sheet).to_be_hidden()
            expect(table_link).to_be_focused()

            # K-05: opened from the table, Escape returns focus to the opener.
            table_link.click()
            wait_for_path(page, lambda path: path == customer_path)
            expect(sheet).to_be_visible()
            page.keyboard.press("Escape")
            wait_for_path(page, lambda path: path == CUSTOMERS_PATH)
            expect(sheet).to_be_hidden()
            expect(table_link).to_be_focused()

            # K-04: the first Escape closes the archive confirmation only, the second the sheet.
            table_link.click()
            wait_for_path(page, lambda path: path == customer_path)
            expect(sheet).to_be_visible()
            confirmation = page.get_by_role("dialog", name=ARCHIVE_CONFIRMATION, exact=True)
            sheet.get_by_role("button", name=ARCHIVE, exact=True).click()
            expect(confirmation).to_be_visible()
            page.keyboard.press("Escape")
            expect(confirmation).to_be_hidden()
            page.wait_for_timeout(SETTLE_MS)
            expect(sheet).to_be_visible()
            assert path_of(page) == customer_path
            assert [entry for entry in seen if entry[1].endswith("/archive")] == [], seen
            page.keyboard.press("Escape")
            wait_for_path(page, lambda path: path == CUSTOMERS_PATH)
            expect(sheet).to_be_hidden()

            # K-04: Escape in the edit form acts as "Anuluj"; the second Escape closes the sheet.
            table_link.click()
            wait_for_path(page, lambda path: path == customer_path)
            expect(sheet).to_be_visible()
            sheet.get_by_role("button", name=EDIT, exact=True).click()
            expect(sheet.get_by_role("button", name=SAVE_EDIT, exact=True)).to_be_visible()
            page.keyboard.press("Escape")
            expect(sheet.get_by_role("button", name=EDIT, exact=True)).to_be_visible()
            page.wait_for_timeout(SETTLE_MS)
            expect(sheet).to_be_visible()
            assert path_of(page) == customer_path
            assert [entry for entry in seen if entry[0] == "PUT"] == [], seen
            page.keyboard.press("Escape")
            wait_for_path(page, lambda path: path == CUSTOMERS_PATH)
            expect(sheet).to_be_hidden()

            # K-05 contrast: with the sheet closed the same Tab walk reaches the region and
            # the table link, so the containment above is the sheet's, not the page's.
            search.focus()
            reached_region = reached_link = False
            for _ in range(FOCUS_PRESSES):
                page.keyboard.press("Tab")
                reached_region = reached_region or region.evaluate(
                    "(element) => element === document.activeElement"
                )
                reached_link = reached_link or table_link.evaluate(
                    "(element) => element === document.activeElement"
                )
            assert reached_region, "the Tab walk never reached the list region"
            assert reached_link, "the Tab walk never reached the customer's table link"

            # K-01 (f)-(h): at 390x844 with the sheet closed the region scrolls, the page not.
            page.set_viewport_size({"width": 390, "height": 844})
            expect(sheet).to_be_hidden()
            assert_page_does_not_scroll_sideways(page)
            overflow = cast(
                dict[str, int],
                region.evaluate(
                    "(element) => ({scroll: element.scrollWidth, client: element.clientWidth})"
                ),
            )
            assert overflow["scroll"] > overflow["client"], overflow
            scrolled = region.evaluate(
                "(element) => { element.scrollLeft = 50; return element.scrollLeft; }"
            )
            assert scrolled > 0, scrolled

            # K-06: the create is the scene's only write.
            assert writes(seen) == [("POST", "/api/customers")], writes(seen)
            context.close()
        finally:
            browser.close()
