"""EKO-1-43 K-02, level 2 (composed browser): after a successful logout from a shell page, no login
start carries the page the user left, even when a shell request answers 401 during the logout.

A rep logs in through the public listener, the real backend and running Keycloak (MFA), and opens
`/klienci`. The SPA's customer-list request is held by Playwright's route interception, so it is
still in flight when the logout is clicked. Once the backend has ended the session (the old cookie
gets 401 on `/api/auth/session`), the held request is let through and gets a real 401 from the
backend. Two orders of arrival are covered here (K-02 edges a and b):

- (a) the 401 arrives while the logout POST is in flight: the POST is sent to the backend by the
  test (`route.fetch`), and its answer reaches the page only after the 401 has;
- (b) the 401 arrives after the logout's answer, while the SPA's document load of `/` is held.

Each asserts that every main-frame login start after the click carries `return_to=/` and that
there is at least one; that a main-frame document load of `/` (its request, then its commit) comes
before the first of them; that Keycloak's form is shown; and that the old cookie gets 401.

Contrast: the same held request answering 401 with no logout click (the session is ended behind
the SPA's back) starts exactly one login, carrying `/klienci?x=1` (today's behaviour, K-05).

Route A (gate 1, G-1 A): the product fix in `frontend/src/api/` is made after this test. On the
tree without it, (a) and (b) are red by design; the contrast is green on both trees. The other
edges of K-02 (a request sent after the click, several held requests, the logout POST itself
answering 401, a failed logout then a retry, other routes and a manager session) are left to the
frontend tests. When `EKO143_TRACE_DIR` is set, each run's redacted trace (`eko143_trace`) is
written there (outside the repository).
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import (
    Error,
    Frame,
    Locator,
    Page,
    Request,
    Route,
    expect,
    sync_playwright,
)
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from tests.runtime import eko201_login as app
from tests.runtime import eko202_live as live
from tests.runtime import test_eko201_k03_shell_browser as k03
from tests.runtime.conftest import Composition, Started
from tests.runtime.eko143_trace import CLICK, Trace

pytestmark = pytest.mark.runtime
CUSTOMERS = "/api/customers"
LOGOUT_PATH = "/api/auth/logout"
SHELL_PAGE = "/klienci"
SHELL_PAGE_WITH_QUERY = "/klienci?x=1"
TIMEOUT_MS = 30_000
# How long the unchanged SPA is given to request a login start after a delivered 401 before the
# test moves on; a SPA that requests none spends the whole window here. Not a pass condition: a
# login start requested later is still recorded and judged.
LOGIN_START_WINDOW_MS = 5_000


def is_api(request: Request, path: str) -> bool:
    return urlsplit(request.url).path == path


class Held:
    """The first request `matches` accepts after `arm()`, kept paused until the test lets it go."""

    def __init__(self, page: Page, name: str, matches: Callable[[Request], bool]) -> None:
        self.page = page
        self.name = name
        self.matches = matches
        self.armed = False
        self.route: Route | None = None
        page.route(lambda url: True, self._handle)

    def _handle(self, route: Route) -> None:
        if self.armed and self.route is None and self.matches(route.request):
            self.route = route
            return
        route.fallback()

    def arm(self) -> None:
        self.armed = True

    def wait(self) -> Route:
        deadline = time.monotonic() + TIMEOUT_MS / 1000
        while self.route is None:
            assert time.monotonic() < deadline, f"{self.name}: the SPA never sent it"
            self.page.wait_for_timeout(20)
        return self.route


@dataclass
class MainFrame:
    """Main-frame navigation requests and commits, in the order Playwright reports them."""

    page: Page
    composition: Composition
    steps: list[tuple[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.page.on("request", self._request)
        self.page.on("framenavigated", self._commit)

    def _request(self, request: Request) -> None:
        if request.is_navigation_request() and request.frame == self.page.main_frame:
            self.steps.append(("request", request.url))

    def _commit(self, frame: Frame) -> None:
        if frame == self.page.main_frame:
            self.steps.append(("commit", frame.url))

    def login_starts(self, since: int) -> list[tuple[int, str]]:
        """(index, return_to) of each main-frame login start from step `since` on."""
        found = []
        for index, (kind, url) in enumerate(self.steps[since:], start=since):
            target = k03.login_target(url, self.composition) if kind == "request" else None
            if target is not None:
                found.append((index, target))
        return found

    def root_load(self, since: int, origin: str) -> int | None:
        """Index of the first commit of a main-frame document load of `/` from step `since` on:
        a navigation request for `/` and then its commit (a same-document change has no
        request)."""
        requested = False
        for index, (kind, url) in enumerate(self.steps[since:], start=since):
            if url != origin + "/":
                continue
            if kind == "request":
                requested = True
            elif requested:
                return index
        return None


class ApiInFlight:
    """The application's `/api/` requests that have neither finished nor failed."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.pending: set[Request] = set()
        page.on("request", self._sent)
        page.on("requestfinished", self._done)
        page.on("requestfailed", self._done)

    def _sent(self, request: Request) -> None:
        if urlsplit(request.url).path.startswith("/api/"):
            self.pending.add(request)

    def _done(self, request: Request) -> None:
        self.pending.discard(request)

    def settle_except(self, held: Request) -> None:
        deadline = time.monotonic() + TIMEOUT_MS / 1000
        while self.pending - {held}:
            open_paths = sorted(urlsplit(r.url).path for r in self.pending - {held})
            assert time.monotonic() < deadline, f"shell requests stay open: {open_paths}"
            self.page.wait_for_timeout(20)


def unique(name: str) -> str:
    return live.unique(f"eko143-{name}")


@contextmanager
def logged_in_rep(started: Started, chromium_executable: Path, name: str) -> Iterator[Page]:
    """A fresh rep account logged in through Keycloak's pages (OTP enrolment), on `/`."""
    composition = started.composition
    username, password = unique(name), live.new_password()
    live.Realm(composition).create_account(username, password, ["rep"])
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=str(chromium_executable),
            headless=True,
            args=[app.browser_host_rules(composition)],
        )
        try:
            context = k03.new_context(browser)
            page = context.new_page()
            app.browser_login(page, composition, username, password, "/")
            # Nothing of the landing page may still be open when the test starts tracking requests.
            page.wait_for_load_state("networkidle")
            yield page
            context.close()
        finally:
            browser.close()


def session_of(page: Page) -> str:
    cookie = next(c for c in page.context.cookies() if c["name"] == app.SESSION_COOKIE)
    return str(cookie["value"])


def open_shell_holding_the_list(page: Page, url: str, customers: Held) -> Request:
    """Open a shell page with its customer-list request held and every other request settled."""
    in_flight = ApiInFlight(page)
    customers.arm()
    page.goto(url)
    held = customers.wait().request
    expect(page.get_by_role("heading", level=1, name="Klienci")).to_be_visible(timeout=TIMEOUT_MS)
    expect(logout_button(page)).to_be_visible()
    in_flight.settle_except(held)
    return held


def logout_button(page: Page) -> Locator:
    return page.get_by_role("region", name=k03.ACCOUNT).get_by_role("button", name=k03.LOGOUT)


def release_into_401(page: Page, held: Held, session: str, trace: Trace) -> None:
    """Let the held list request reach the backend now, carrying the session cookie it was sent
    with (the browser may have dropped it meanwhile), and wait until its answer is delivered."""
    route = held.wait()
    headers = {**route.request.headers, "cookie": f"{app.SESSION_COOKIE}={session}"}
    trace.mark(f"release {held.name}")
    with page.expect_response(lambda r: r.request == route.request, timeout=TIMEOUT_MS) as got:
        route.continue_(headers=headers)
    assert got.value.status == 401, f"{held.name}: answered {got.value.status}, not 401"
    got.value.finished()


def watch_for_login_start(page: Page, frame: MainFrame, since: int, trace: Trace) -> None:
    """Give a SPA that reacts to the delivered 401 the time to request its login start."""
    if frame.login_starts(since):
        trace.mark("a login start was already requested")
        return
    try:
        page.wait_for_event(
            "request",
            predicate=lambda r: (
                r.is_navigation_request()
                and r.frame == page.main_frame
                and k03.login_target(r.url, frame.composition) is not None
            ),
            timeout=LOGIN_START_WINDOW_MS,
        )
        trace.mark("a login start was requested")
    except PlaywrightTimeout:
        trace.mark("no login start requested within the window")


def let_go(route: Route, trace: Trace, name: str, action: Callable[[Route], None]) -> None:
    """Let a held route proceed; a route whose navigation or document is gone can only fail."""
    trace.mark(f"release {name}")
    try:
        action(route)
    except Error as gone:
        trace.mark(f"{name}: could not be let through ({type(gone).__name__})")


def assert_login_from_root(
    page: Page, frame: MainFrame, since: int, session: str, trace: Trace, name: str
) -> None:
    composition = frame.composition
    reached_form = k03.at_keycloak_form(page, composition)
    trace.write(name)
    shown = [f"{kind} {trace.redact(url)}" for kind, url in frame.steps[since:]]
    starts = frame.login_starts(since)
    assert reached_form, f"after logout: no login form (silent SSO?): {shown}"
    assert starts, f"after logout: no login start: {shown}"
    assert [target for _, target in starts] == ["/"] * len(starts), (
        f"after logout: login starts {[target for _, target in starts]}: {shown}"
    )
    root = frame.root_load(since, app.app_origin(composition))
    assert root is not None and root < starts[0][0], (
        f"after logout: no document load of / before the login start: {shown}"
    )
    k03.shell_absent(page)
    assert app.session_view(composition, session).status_code == 401


def test_k02_401_after_the_logout_answer_still_starts_the_login_from_the_root(
    keycloak_running: Started, chromium_executable: Path
) -> None:
    """Edge (b): the 401 arrives after the logout's answer, before the load of `/` commits."""
    composition = keycloak_running.composition
    origin = app.app_origin(composition)
    with logged_in_rep(keycloak_running, chromium_executable, "after") as page:
        session = session_of(page)
        trace = Trace(page, composition)
        frame = MainFrame(page, composition)
        customers = Held(page, "customer list", lambda r: is_api(r, CUSTOMERS))
        root = Held(
            page,
            "document load of /",
            lambda r: r.is_navigation_request() and r.url == origin + "/",
        )
        open_shell_holding_the_list(page, origin + SHELL_PAGE, customers)
        root.arm()
        click = len(frame.steps)
        trace.mark(CLICK)
        with page.expect_response(lambda r: is_api(r.request, LOGOUT_PATH)) as answered:
            logout_button(page).click()
        assert answered.value.status == 200, f"logout answered {answered.value.status}"
        held_root = root.wait()
        # The backend has ended the session before the held request goes on.
        assert app.session_view(composition, session).status_code == 401
        release_into_401(page, customers, session, trace)
        watch_for_login_start(page, frame, click, trace)
        let_go(held_root, trace, root.name, lambda route: route.continue_())
        assert_login_from_root(page, frame, click, session, trace, "k02-b-after-logout-answer")


def test_k02_401_while_the_logout_post_is_in_flight_still_starts_the_login_from_the_root(
    keycloak_running: Started, chromium_executable: Path
) -> None:
    """Edge (a): the 401 reaches the page before the logout's answer does."""
    composition = keycloak_running.composition
    origin = app.app_origin(composition)
    with logged_in_rep(keycloak_running, chromium_executable, "during") as page:
        session = session_of(page)
        trace = Trace(page, composition)
        frame = MainFrame(page, composition)
        customers = Held(page, "customer list", lambda r: is_api(r, CUSTOMERS))
        logout_call = Held(
            page, "logout POST", lambda r: is_api(r, LOGOUT_PATH) and r.method == "POST"
        )
        open_shell_holding_the_list(page, origin + SHELL_PAGE, customers)
        logout_call.arm()
        click = len(frame.steps)
        trace.mark(CLICK)
        logout_button(page).click()
        held_logout = logout_call.wait()
        trace.mark("logout POST sent to the backend by the test")
        answer = held_logout.fetch()
        assert answer.status == 200, f"logout answered {answer.status}"
        assert app.session_view(composition, session).status_code == 401
        release_into_401(page, customers, session, trace)
        watch_for_login_start(page, frame, click, trace)
        let_go(held_logout, trace, "logout answer", lambda route: route.fulfill(response=answer))
        assert_login_from_root(page, frame, click, session, trace, "k02-a-during-logout-post")


def test_k02_contrast_401_without_a_logout_starts_one_login_with_the_page_left(
    keycloak_running: Started, chromium_executable: Path
) -> None:
    composition = keycloak_running.composition
    origin = app.app_origin(composition)
    with logged_in_rep(keycloak_running, chromium_executable, "contrast") as page:
        session = session_of(page)
        trace = Trace(page, composition)
        frame = MainFrame(page, composition)
        customers = Held(page, "customer list", lambda r: is_api(r, CUSTOMERS))
        open_shell_holding_the_list(page, origin + SHELL_PAGE_WITH_QUERY, customers)
        start = len(frame.steps)
        # The session ends behind the SPA's back: no logout click, an expired session to the SPA.
        trace.mark("session ended through the API, not the SPA")
        assert app.logout(composition, session).status_code == 200
        release_into_401(page, customers, session, trace)
        reached_form = k03.at_keycloak_form(page, composition)
        trace.write("k02-contrast-no-logout")
        shown = [f"{kind} {trace.redact(url)}" for kind, url in frame.steps[start:]]
        assert reached_form, f"no login form: {shown}"
        assert [target for _, target in frame.login_starts(start)] == [SHELL_PAGE_WITH_QUERY], shown
        assert frame.root_load(start, origin) is None, shown


def test_k01_contrast_logout_with_nothing_in_flight_starts_no_login_with_the_page_left(
    keycloak_running: Started, chromium_executable: Path
) -> None:
    """K-01's contrast, on the same instrumentation: K-03's step 5 (open `/klienci`, log out), but
    the network is idle at the click, so no shell request can answer 401 during the logout. Under
    hypothesis 2 no login start carries `/klienci`; it holds on the trees before and after the
    fix alike."""
    composition = keycloak_running.composition
    origin = app.app_origin(composition)
    with logged_in_rep(keycloak_running, chromium_executable, "idle") as page:
        session = session_of(page)
        trace = Trace(page, composition)
        frame = MainFrame(page, composition)
        page.goto(origin + SHELL_PAGE)
        expect(page.get_by_role("heading", level=1, name="Klienci")).to_be_visible(
            timeout=TIMEOUT_MS
        )
        page.wait_for_load_state("networkidle")
        click = len(frame.steps)
        trace.mark(CLICK)
        logout_button(page).click()
        assert_login_from_root(page, frame, click, session, trace, "k01-contrast-idle-click")
