"""EKO-2-03 against the running composition: the P2 sign-in look of Keycloak's login pages.

- K-02: the login page's theme stylesheet and every image it names are served by the auth
  listener from the page's own origin with the right content type and the repository's bytes;
  a fixture image without one referenced PNG fails naming it. In the browser no request leaves
  the auth or app origins, Keycloak's own form, error area and reveal control work.
- K-03: two panels side by side at 1280 px, a top band without the claim at 390 px, the same
  at the edge widths, under a dark operating-system scheme and with images blocked; with the
  realm's login theme cleared the page has no panel.
- K-04: "Witaj ponownie" and the lead only on the sign-in page; every other state keeps
  Keycloak's own heading (EKO-2-01 evidence, the OTP pages "Zaloguj się" after Q-A3 A), labels
  and fields inside the same frame; the parent's "Eko_CRM" header text stays in the markup and
  the accessibility tree, visually hidden (G-8 A).
- K-05: with `resetPasswordAllowed` false (the export) no reset link or text; switched to true,
  Keycloak's own link shows and works.
- K-06: the enrolment capture refuses an unmasked QR code; the masked images hold no QR code,
  the unmasked contrast does; the written evidence holds no run secret or password.
- K-07 and ADR-0003-C58 (live half): screenshots of every state at both widths; every parent
  hook the review entry lists is rendered by the sign-in, OTP code, enrolment, update-password
  and error pages.

When EKO203_EVIDENCE_DIR is set, the screenshots are written there (K-07 evidence);
otherwise to a temporary directory. Every account is invented (ADR-0005).
"""

import os
import re
import secrets
import subprocess
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

import httpx
import pytest
from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from app.core.settings import without_default_port
from tests.runtime import eko201_login as app
from tests.runtime import eko203_capture as cap
from tests.runtime.conftest import Composition, Started
from tests.runtime.keycloak_client import RealmClient
from tests.runtime.test_eko201_k07_theme_image import docker
from tests.support import eko112_fixtures as eko112
from tests.support import eko201_keycloak as accounts
from tests.support import eko203_images as images
from tests.support import eko203_theme as t3
from tests.support import theme_checks as tc
from tests.support import totp
from tests.support.repo import REPO_ROOT

pytestmark = pytest.mark.runtime

EVIDENCE_PAGES = REPO_ROOT / "docs" / "evidence" / "EKO-2-01" / "pages"
# The parent's own Polish texts these pages show (keycloak-themes-26.8.1.jar,
# theme/base/login/messages/messages_pl.properties).
INVALID_CREDENTIALS = "Nieprawidłowa nazwa użytkownika lub hasło."
INVALID_CODE = "Nieprawidłowy kod uwierzytelnienia."
ERROR_TITLE = "Przykro nam..."
RESET_TEXTS = ("Nie pamiętasz hasła?", "Nie pamiętam hasła")
P2_OTP_TEXTS = ("Wróć do logowania", "Potwierdź logowanie")
ACCOUNTS = {"pages": "eko203-pages", "locked": "eko203-locked", "required": "eko203-required"}
HOOK_STATES = ("login", "mfa-code", "mfa-enrolment", "required-password", "error")


# Helpers ------------------------------------------------------------------------------------


def auth_origin(composition: Composition) -> str:
    env = composition.env
    return without_default_port(f"https://{env['AUTH_HOST']}:{env['PROXY_HTTPS_PORT']}")


def breakglass(master: RealmClient) -> str:
    env = master.composition.env
    return master.direct_master_token(
        eko112.ACCOUNTS["breakglass_one"], env[eko112.PASSWORD_VARIABLES["breakglass_one"]]
    )


def ensure_account(master: RealmClient, token: str, key: str, password: str, **kw: bool) -> None:
    """An invented staff account of this task (its own names, so the lockout here never
    touches another carrier's account)."""
    username = ACCOUNTS[key]
    found = master.admin_json(
        token, "GET", "users", params={"username": username, "exact": "true"}, realm="eko"
    )
    if not found:
        created = master.admin(
            token,
            "POST",
            "users",
            json_body={
                "username": username,
                "email": f"{username}@example.org",
                "firstName": "EKO203",
                "lastName": "Synthetic",
                "enabled": True,
                "emailVerified": True,
            },
            realm="eko",
        )
        assert created.status_code == 201, created.status_code
        found = master.admin_json(
            token, "GET", "users", params={"username": username, "exact": "true"}, realm="eko"
        )
    user_id = found[0]["id"]
    reset = master.admin(
        token,
        "PUT",
        f"users/{user_id}/reset-password",
        json_body={"type": "password", "value": password, "temporary": kw.get("temporary", False)},
        realm="eko",
    )
    assert reset.status_code == 204, reset.status_code
    [client] = master.admin_json(
        token, "GET", "clients", params={"clientId": "eko-backend"}, realm="eko"
    )
    rep = master.admin_json(token, "GET", f"clients/{client['id']}/roles/rep", realm="eko")
    assigned = master.admin(
        token, "POST", f"users/{user_id}/role-mappings/clients/{client['id']}", json_body=[rep],
        realm="eko",
    )  # fmt: skip
    assert assigned.status_code == 204, assigned.status_code


def set_realm(master: RealmClient, token: str, **values: Any) -> dict[str, Any]:
    """Set realm attributes; returns their previous values."""
    realm = master.admin_json(token, "GET", "", realm="eko")
    before = {key: realm.get(key) for key in values}
    realm.update(values)
    assert master.admin(token, "PUT", "", json_body=realm, realm="eko").status_code == 204
    return before


def evidence_heading(state: str) -> str:
    document = (EVIDENCE_PAGES / f"{state}.html").read_text(encoding="utf-8")
    match = re.search(r'(?s)<h1\b[^>]*id="kc-page-title"[^>]*>(.*?)</h1>', document)
    assert match is not None, state
    text = re.sub(r"(?s)<!--.*?-->", " ", match.group(1))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()


def evidence_fields(state: str) -> tuple[list[str], list[str]]:
    return fields_of((EVIDENCE_PAGES / f"{state}.html").read_text(encoding="utf-8"))


def fields_of(document: str) -> tuple[list[str], list[str]]:
    """Ids of the visible inputs and the label texts of a page."""
    inputs = [
        m.group(2)
        for m in re.finditer(r"<input\b([^>]*)\bid=\"([^\"]+)\"([^>]*)>", document)
        if 'type="hidden"' not in m.group(1) + m.group(3)
    ]
    labels = [
        re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).replace("*", "").strip()
        for m in re.finditer(r"(?s)<label\b[^>]*>(.*?)</label>", document)
    ]
    return inputs, labels


def error_texts(page: Page) -> list[str]:
    found = page.locator(".kc-feedback-text").all_inner_texts()
    return [re.sub(r"\s+", " ", text).strip() for text in found if text.strip()]


def wait(page: Page) -> None:
    page.wait_for_load_state("networkidle")


def submit(page: Page) -> None:
    page.locator("input[type=submit], button[type=submit]").first.click()
    wait(page)


@dataclass
class Walk:
    """What the walk saw, per page state."""

    seen: dict[str, dict[str, Any]] = field(default_factory=dict)
    documents: dict[str, str] = field(default_factory=dict)
    findings: list[str] = field(default_factory=list)
    requests: list[str] = field(default_factory=list)
    errors: dict[str, list[str]] = field(default_factory=dict)
    widths: dict[int, dict[str, Any]] = field(default_factory=dict)
    dark: dict[str, Any] = field(default_factory=dict)
    light: dict[str, Any] = field(default_factory=dict)
    blocked: dict[int, dict[str, Any]] = field(default_factory=dict)
    long_username: dict[str, Any] = field(default_factory=dict)
    lockout_narrow: dict[str, Any] = field(default_factory=dict)
    lockout_box: dict[str, Any] | None = None
    reveal: tuple[str | None, str | None] = (None, None)
    aria_header: str = ""
    hooks_missing: list[str] = field(default_factory=list)
    screenshots: list[Path] = field(default_factory=list)
    schemes: dict[str, tuple[list[str], list[str]]] = field(default_factory=dict)
    clearance: dict[str, list[str]] = field(default_factory=dict)
    unmasked: Path | None = None
    unmasked_refused: str = ""
    empty_mask_refused: str = ""
    run_secrets: list[str] = field(default_factory=list)


def launch(playwright: Playwright, chromium: Path, composition: Composition) -> Browser:
    return playwright.chromium.launch(
        executable_path=str(chromium), headless=True, args=[app.browser_host_rules(composition)]
    )


def new_page(
    browser: Browser, width: int = 1280, scheme: Literal["light", "dark"] = "light"
) -> Page:
    context = browser.new_context(
        ignore_https_errors=True,
        viewport={"width": width, "height": 900 if width > 760 else 844},
        locale="pl-PL",
        color_scheme=scheme,
    )
    return context.new_page()


def at_width(page: Page, width: int) -> dict[str, Any]:
    page.set_viewport_size({"width": width, "height": 900 if width > 760 else 844})
    return cap.observe(page)


@pytest.fixture(scope="module")
def master(keycloak_running: Started) -> Iterator[RealmClient]:
    client = RealmClient(keycloak_running.composition, "master")
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="module")
def shots_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    chosen = os.environ.get("EKO203_EVIDENCE_DIR")
    directory = Path(chosen) if chosen else tmp_path_factory.mktemp("eko203-shots")
    directory.mkdir(parents=True, exist_ok=True)
    return directory


@pytest.fixture(scope="module")
def walk(
    keycloak_running: Started,
    master: RealmClient,
    chromium_executable: Path,
    shots_dir: Path,
    tmp_path_factory: pytest.TempPathFactory,
) -> Walk:
    """One walk over every page state, with the realm's reset setting as in the export."""
    composition = keycloak_running.composition
    token = breakglass(master)
    passwords = {key: "synthetic-" + secrets.token_urlsafe(24) for key in ACCOUNTS}
    updated = "synthetic-" + secrets.token_urlsafe(24)
    ensure_account(master, token, "pages", passwords["pages"])
    ensure_account(master, token, "locked", passwords["locked"])
    ensure_account(master, token, "required", passwords["required"], temporary=True)
    result = Walk(run_secrets=[*passwords.values(), updated])
    capture = cap.MaskedCapture(shots_dir)
    scratch = tmp_path_factory.mktemp("eko203-unmasked")
    login_url = f"{app.app_origin(composition)}/api/auth/login?return_to=%2F"
    origins = {auth_origin(composition), app.app_origin(composition)}
    previous = set_realm(master, token, resetPasswordAllowed=False)
    try:
        with sync_playwright() as playwright:
            browser = launch(playwright, chromium_executable, composition)
            try:
                walk_pages(browser, result, capture, scratch, login_url, passwords, updated)
            finally:
                browser.close()
    finally:
        # QA: a fresh token; the one taken before the walk expires during it (401 on restore).
        set_realm(master, breakglass(master), **previous)
    result.requests = [
        url
        for url in result.requests
        if urlsplit(url).scheme in ("http", "https")
        and f"{urlsplit(url).scheme}://{urlsplit(url).netloc}" not in origins
    ]
    result.screenshots = capture.written
    return result


def walk_pages(
    browser: Browser,
    result: Walk,
    capture: cap.MaskedCapture,
    scratch: Path,
    login_url: str,
    passwords: dict[str, str],
    updated: str,
) -> None:
    def record(page: Page) -> None:
        page.on("request", lambda request: result.requests.append(request.url))

    def take(state: str, page: Page) -> None:
        result.seen[state] = cap.observe(page)
        result.documents[state] = page.content()
        result.errors[state] = error_texts(page)

    # Sign-in page: frame, widths, form, reveal, hooks, light colours.
    page = new_page(browser)
    record(page)
    page.goto(login_url, wait_until="networkidle")
    take("login", page)
    result.light = result.seen["login"]
    for width in (1280, 1000, 761, 760, 390, 360, 320):
        result.widths[width] = at_width(page, width)
    at_width(page, 1280)
    result.aria_header = page.locator("#kc-header").aria_snapshot()
    capture.shoot("login", page)
    before = page.locator("#password").get_attribute("type")
    page.locator("#password-show-password").click()
    result.reveal = (before, page.locator("#password").get_attribute("type"))
    page.locator("#password-show-password").click()

    # Empty submit, then wrong credentials (Keycloak's own messages in its own error area).
    page.click("#kc-login")
    wait(page)
    take("login-empty", page)
    page.fill("#username", accounts.MARKUP_USERNAME)
    page.fill("#password", "synthetic-wrong-" + secrets.token_hex(6))
    page.click("#kc-login")
    wait(page)
    take("login-error", page)
    result.schemes["login-error"] = cap.dark_and_light(page)
    at_width(page, 390)
    page.fill("#username", "eko203-" + "x" * 240)
    result.long_username = cap.observe(page)
    at_width(page, 1280)

    # Lockout: five failures, then the right password is still refused.
    for attempt in range(5):
        page.fill("#username", ACCOUNTS["locked"])
        page.fill("#password", f"synthetic-wrong-{attempt}-{secrets.token_hex(4)}")
        page.click("#kc-login")
        wait(page)
    page.fill("#username", ACCOUNTS["locked"])
    page.fill("#password", passwords["locked"])
    page.click("#kc-login")
    wait(page)
    take("lockout", page)
    result.schemes["lockout"] = cap.dark_and_light(page)
    at_width(page, 390)
    result.lockout_narrow = cap.observe(page)
    error = page.locator(".kc-feedback-text").first
    main = page.locator(".pf-v5-c-login__main").bounding_box()
    box = error.bounding_box()
    result.lockout_box = {"error": box, "main": main}
    page.context.close()

    # Enrolment (required action), masked; the unmasked contrast goes to a scratch directory.
    page = new_page(browser)
    record(page)
    page.goto(login_url, wait_until="networkidle")
    page.fill("#username", ACCOUNTS["required"])
    page.fill("#password", passwords["required"])
    page.click("#kc-login")
    wait(page)
    raw = page.locator("#totpSecret").input_value()
    result.run_secrets.append(raw)
    take("mfa-enrolment", page)
    result.schemes["mfa-enrolment"] = cap.dark_and_light(page)
    try:
        cap.MaskedCapture(scratch).shoot("refused", page)
    except AssertionError as refused:
        result.unmasked_refused = str(refused)
    try:
        cap.MaskedCapture(scratch).shoot(
            "empty-mask", page, masks=[page.locator("#eko203-no-such-element")]
        )
    except AssertionError as refused:
        result.empty_mask_refused = str(refused)
    page.screenshot(path=str(scratch / "unmasked.png"), full_page=True)
    result.unmasked = scratch / "unmasked.png"
    capture.shoot("mfa-enrolment", page, masks=[page.locator("#kc-totp-secret-qr-code")])
    step = totp.time_step()
    page.fill("#totp", totp.totp(totp.keycloak_key(raw), step))
    page.fill("#userLabel", "eko203-required-device")
    submit(page)
    take("required-password", page)
    result.schemes["required-password"] = cap.dark_and_light(page)
    capture.shoot("required-password", page)
    # R-04: a long revealed password at 390 px stays clear of the reveal control, and so does
    # the status icon of a refused confirmation.
    at_width(page, 390)
    long_password = "synthetic-" + secrets.token_urlsafe(30)
    result.run_secrets.append(long_password)
    for field_id in ("password-new", "password-confirm"):
        page.fill(f"#{field_id}", long_password)
        page.locator(f"#{field_id}-show-password").click()
        result.clearance[f"required-password {field_id}"] = cap.clearance_findings(
            "required-password", page, field_id
        )
    page.fill("#password-confirm", long_password + "-mismatch")
    submit(page)
    at_width(page, 390)
    result.clearance["required-password mismatch"] = cap.clearance_findings(
        "required-password-mismatch", page, "password-confirm"
    )
    at_width(page, 1280)
    page.fill("#password-new", updated)
    page.fill("#password-confirm", updated)
    submit(page)
    page.context.close()

    # OTP code page, refused code, then a completed login.
    page = new_page(browser)
    record(page)
    page.goto(login_url, wait_until="networkidle")
    page.fill("#username", ACCOUNTS["required"])
    page.fill("#password", updated)
    page.click("#kc-login")
    wait(page)
    take("mfa-code", page)
    capture.shoot("mfa-code", page)
    at_width(page, 390)
    result.clearance["mfa-code kc-attempted-username"] = cap.clearance_findings(
        "mfa-code", page, "kc-attempted-username"
    )
    at_width(page, 1280)
    valid = {totp.totp(totp.keycloak_key(raw), item) for item in range(step - 2, step + 4)}
    wrong = next(code for code in ("000000", "111111", "222222") if code not in valid)
    page.fill("#otp", wrong)
    submit(page)
    take("mfa-code-error", page)
    result.schemes["mfa-code-error"] = cap.dark_and_light(page)
    next_step = max(totp.time_step(), step + 1)
    while totp.time_step() < next_step:
        time.sleep(1)
    page.fill("#otp", totp.totp(totp.keycloak_key(raw), next_step))
    submit(page)
    result.seen["completed"] = {"url": page.url, "app": login_url.split("/api/", 1)[0]}
    page.context.close()

    # Keycloak's error page, reached by an authorization request it refuses.
    page = new_page(browser)
    record(page)
    page.goto(login_url, wait_until="networkidle")
    refused_url = re.sub(
        r"redirect_uri=[^&]+", "redirect_uri=https%3A%2F%2Finvalid.example%2Fcb", page.url
    )
    assert refused_url != page.url, "premise: the login URL names a redirect_uri"
    page.goto(refused_url, wait_until="networkidle")
    take("error", page)
    capture.shoot("error", page)
    hook_pages = {state: result.documents[state] for state in HOOK_STATES}
    page.context.close()

    # The same sign-in page under a dark scheme, and with every image request blocked.
    page = new_page(browser, scheme="dark")
    page.goto(login_url, wait_until="networkidle")
    result.dark = cap.observe(page)
    page.context.close()
    for width in (1280, 390):
        page = new_page(browser, width=width)
        page.route(re.compile(r".*\.png(\?.*)?$"), lambda route: route.abort())
        page.goto(login_url, wait_until="networkidle")
        result.blocked[width] = cap.observe(page)
        page.context.close()

    # ADR-0003-C58 (live half): every listed hook is rendered by the five page states.
    listings = t3.latest_entry_listings(tc.REVIEW_RECORD.read_text(encoding="utf-8"))
    page = new_page(browser)
    for hook in listings.hooks:
        present = False
        for document in hook_pages.values():
            inert = document.replace("<script", "<template").replace("</script", "</template")
            page.set_content(inert)
            if page.locator(hook).count() > 0:
                present = True
                break
        if not present:
            result.hooks_missing.append(hook)
    page.context.close()


# K-02 ---------------------------------------------------------------------------------------


Fetch = Callable[[str], httpx.Response]


def served_findings(page_url: str, document: str, fetch: Fetch) -> list[str]:
    """The theme's stylesheet links and every image they name, as served (K-02)."""
    problems: list[str] = []
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(page_url))
    repository = tc.repository_theme()
    links = re.findall(r'<link\b[^>]*href="([^"]*/login/eko-crm/[^"]*\.css)"[^>]*>', document)
    own = [
        href
        for href in links
        if "css/" + href.rsplit("/css/", 1)[-1]
        in {name.removeprefix("login/resources/") for name in repository}
    ]
    if not own:
        return ["the page links no stylesheet of the eko-crm theme"]
    for href in own:
        url = urljoin(page_url, href)
        if "{0.scheme}://{0.netloc}".format(urlsplit(url)) != origin:
            problems.append(f"{href}: not served from the page's origin")
            continue
        sheet = fetch(url)
        if sheet.status_code != 200 or not sheet.headers.get("content-type", "").startswith(
            "text/css"
        ):
            problems.append(f"{href}: {sheet.status_code} {sheet.headers.get('content-type')}")
            continue
        theme_name = "login/resources/css/" + href.rsplit("/css/", 1)[-1]
        for _, written, resolved in t3.image_references({theme_name: sheet.content}):
            image_url = urljoin(url, written)
            name = resolved or written
            if "{0.scheme}://{0.netloc}".format(urlsplit(image_url)) != origin:
                problems.append(f"{name}: not served from the page's origin")
                continue
            image = fetch(image_url)
            kind = image.headers.get("content-type", "")
            if image.status_code != 200 or not kind.startswith("image/png"):
                problems.append(f"{name}: {image.status_code} {kind}")
            elif resolved is None or image.content != repository.get(resolved):
                problems.append(f"{name}: served bytes differ from the repository file")
    return problems


def test_k02_stylesheet_and_images_are_served_from_the_auth_origin(
    keycloak_running: Started,
) -> None:
    composition = keycloak_running.composition
    client = RealmClient(composition, "eko", listener="auth")
    origin = auth_origin(composition)
    try:
        start = app.start_login(composition)
        page = client.request("GET", start.keycloak_path)
        assert page.status_code == 200, page.status_code

        def fetch(url: str) -> httpx.Response:
            parts = urlsplit(url)
            return client.request("GET", parts.path + (f"?{parts.query}" if parts.query else ""))

        assert served_findings(origin + start.keycloak_path, page.text, fetch) == []
        for marker in ('id="kc-form-login"', 'id="username"', 'id="password"', 'id="kc-login"'):
            assert marker in page.text, marker
        # Mutation premise: a root-relative reference is not served by the auth host.
        css = tc.repository_theme()["login/resources/css/eko-crm.css"]
        planted = css.replace(b"url(../img/mark.png)", b"url(/img/mark.png)", 1)
        assert planted != css

        def planted_fetch(url: str) -> httpx.Response:
            if url.endswith("/css/eko-crm.css"):
                return httpx.Response(200, headers={"content-type": "text/css"}, content=planted)
            return fetch(url)

        found = served_findings(origin + start.keycloak_path, page.text, planted_fetch)
        assert any(item.startswith("/img/mark.png:") for item in found), found
    finally:
        client.close()


def test_k02_a_fixture_image_without_one_png_fails_naming_it(
    built_reference: str, tmp_path: Path
) -> None:
    """The same check against a standalone server from a fixture image built `FROM` the
    custom image with one referenced PNG removed; the realm export selects the theme."""
    removed = "login/resources/img/mark.png"
    tag = f"localhost/eko-crm/eko203-fixture:no-png-{secrets.token_hex(4)}"
    (tmp_path / "Dockerfile").write_text(
        f"FROM {built_reference}\nUSER 0\nRUN rm {tc.IMAGE_THEME_DIR}/{removed}\nUSER 1000\n",
        encoding="utf-8",
    )
    docker("build", "-q", "-t", tag, str(tmp_path), timeout=900)
    name = f"eko203-fixture-{secrets.token_hex(4)}"
    admin_password = "synthetic-" + secrets.token_urlsafe(18)
    realm = REPO_ROOT / "identity" / "eko-realm.json"
    try:
        docker(
            "run", "-d", "--name", name, "-p", "127.0.0.1::8080",
            "-e", "KC_BOOTSTRAP_ADMIN_USERNAME=eko203-fixture-admin",
            "-e", f"KC_BOOTSTRAP_ADMIN_PASSWORD={admin_password}",
            "-v", f"{realm.as_posix()}:/opt/keycloak/data/import/eko-realm.json:ro",
            tag, "start-dev", "--import-realm",
        )  # fmt: skip
        port = docker("port", name, "8080/tcp").stdout.decode().split(":")[-1].strip()
        base = f"http://127.0.0.1:{port}"
        # The realm's own public account-console client opens the themed login page.
        query = httpx.QueryParams(
            {
                "client_id": "account-console",
                "redirect_uri": f"{base}/realms/eko/account/",
                "response_type": "code",
                "scope": "openid",
                "code_challenge": "A" * 43,
                "code_challenge_method": "S256",
            }
        )
        with httpx.Client(timeout=15, follow_redirects=True) as client:
            deadline = time.monotonic() + 300
            page: httpx.Response | None = None
            while time.monotonic() < deadline:
                try:
                    page = client.get(f"{base}/realms/eko/protocol/openid-connect/auth?{query}")
                    if page.status_code == 200 and "kc-form-login" in page.text:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(3)
            assert page is not None and "kc-form-login" in page.text, "fixture server not up"
            found = served_findings(str(page.url), page.text, client.get)
        assert [item for item in found if item.startswith(f"{removed}:")], found
        assert all(item.startswith(f"{removed}:") for item in found), found
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)
        subprocess.run(["docker", "rmi", "-f", tag], capture_output=True, check=False)


def test_k02_browser_form_reveal_errors_and_no_foreign_request(walk: Walk) -> None:
    assert walk.requests == [], "a request left the auth and app origins"
    assert walk.reveal == ("password", "text")
    assert walk.errors["login-error"] == [INVALID_CREDENTIALS]
    assert walk.errors["lockout"] == [INVALID_CREDENTIALS]
    assert walk.errors["login-empty"] != [], "an empty submit showed no field message"
    for state in ("login-error", "lockout", "login-empty"):
        document = walk.documents[state]
        for marker in ('id="kc-form-login"', 'id="username"', 'id="password"', 'id="kc-login"'):
            assert marker in document, (state, marker)
    assert accounts.MARKUP_USERNAME not in walk.documents["login-error"]


# K-03 ---------------------------------------------------------------------------------------


def test_k03_two_panels_at_1280_and_a_top_band_at_390(walk: Walk) -> None:
    assert cap.wide_findings("1280", walk.widths[1280]) == []
    assert cap.button_findings("1280", walk.widths[1280]) == []
    assert cap.narrow_findings("390", walk.widths[390]) == []
    assert cap.button_findings("390", walk.widths[390]) == []
    # Contrast: only the width changed, the result reverses.
    assert "390: the panel is not left of the form column" in cap.wide_findings(
        "390", walk.widths[390]
    )
    assert "1280: the panel is not above the form column" in cap.narrow_findings(
        "1280", walk.widths[1280]
    )


def test_k03_edge_widths(walk: Walk) -> None:
    for width in (1000, 761):
        assert cap.wide_findings(str(width), walk.widths[width]) == [], width
    for width in (760, 360, 320):
        assert cap.narrow_findings(str(width), walk.widths[width]) == [], width


def test_k03_long_text_stays_inside_the_form_column_at_390(walk: Walk) -> None:
    assert cap.narrow_findings("long-username", walk.long_username) == []
    assert cap.narrow_findings("lockout-390", walk.lockout_narrow) == []
    assert walk.lockout_box is not None
    error, main = walk.lockout_box["error"], walk.lockout_box["main"]
    assert error["x"] >= main["x"] - 1
    assert error["x"] + error["width"] <= main["x"] + main["width"] + 1


def test_k03_dark_scheme_equals_the_light_run(walk: Walk) -> None:
    assert walk.dark["colours"] == walk.light["colours"]
    for key in ("header", "main", "wrapper", "field", "submit"):
        assert walk.dark[key] == walk.light[key], key
    assert walk.light["colours"]["html"]["color-scheme"] == "light"


def test_k03_geometry_holds_with_images_blocked(walk: Walk) -> None:
    for width, seen in walk.blocked.items():
        problems = cap.wide_findings if width > 760 else cap.narrow_findings
        found = problems(str(width), seen)
        assert found == [], (width, found)
        header = seen["colours"]["header"]
        assert header["background-color"] == cap.FOREST and header["color"] == "rgb(255, 255, 255)"


def test_k03_with_the_login_theme_cleared_there_is_no_panel(
    keycloak_running: Started, master: RealmClient, chromium_executable: Path
) -> None:
    composition = keycloak_running.composition
    token = breakglass(master)
    login_url = f"{app.app_origin(composition)}/api/auth/login?return_to=%2F"
    with sync_playwright() as playwright:
        browser = launch(playwright, chromium_executable, composition)
        try:
            page = new_page(browser)
            page.goto(login_url, wait_until="networkidle")
            assert cap.wide_findings("themed", cap.observe(page)) == []
            page.context.close()
            previous = set_realm(master, token, loginTheme="")
            try:
                page = new_page(browser)
                page.goto(login_url, wait_until="networkidle")
                found = cap.wide_findings("parent", cap.observe(page))
                page.context.close()
            finally:
                set_realm(master, token, **previous)
        finally:
            browser.close()
    assert "parent: the panel is not the P2 forest panel" in found, found


# K-04 ---------------------------------------------------------------------------------------


def test_k04_only_the_sign_in_page_carries_the_p2_heading_and_lead(walk: Walk) -> None:
    for state in ("login", "login-error", "lockout"):
        seen = walk.seen[state]
        assert cap.heading_findings(state, seen, t3.HEADING) == []
        assert cap.lead(seen) == t3.LEAD, state
        assert cap.frame_findings(state, seen) == []
    assert cap.claim_shown(walk.seen["login"])
    others = {
        "mfa-enrolment": evidence_heading("mfa-enrolment"),
        "required-password": evidence_heading("required-password"),
        "mfa-code": t3.BUTTON,  # Q-A3 A: the overridden doLogIn
        "mfa-code-error": t3.BUTTON,
        "error": ERROR_TITLE,
    }
    for state, heading in others.items():
        seen = walk.seen[state]
        assert cap.frame_findings(state, seen) == [], state
        assert cap.heading_findings(state, seen, heading) == [], state
        assert cap.lead(seen) is None, state
        assert t3.HEADING not in accounts.visible_text(walk.documents[state]), state


def test_k04_fields_and_labels_are_keycloaks_own(walk: Walk) -> None:
    for state in (
        "login-error",
        "lockout",
        "mfa-enrolment",
        "required-password",
        "mfa-code",
        "mfa-code-error",
    ):
        assert fields_of(walk.documents[state]) == evidence_fields(state), state


def test_k04_otp_page_has_no_p2_back_link_lead_or_account_address(walk: Walk) -> None:
    for state in ("mfa-code", "mfa-code-error"):
        text = accounts.visible_text(walk.documents[state])
        for phrase in (*P2_OTP_TEXTS, "@example.org", t3.LEAD):
            assert phrase not in text, (state, phrase)
    assert walk.errors["mfa-code-error"] == [INVALID_CODE]
    completed = walk.seen["completed"]
    assert completed["url"].startswith(completed["app"]), "the code login did not finish"


def test_k04_header_text_hidden_but_in_markup_and_accessibility_tree(walk: Walk) -> None:
    hidden = walk.seen["login"]["hiddenText"]
    assert hidden is not None and hidden["text"] == "Eko_CRM"
    assert hidden["width"] <= 1, "the parent's header text is visible"
    assert "Eko_CRM" in walk.aria_header
    assert "ekocrm" not in walk.aria_header.replace(" ", "").lower()


# K-05 ---------------------------------------------------------------------------------------


def test_k05_reset_link_follows_the_realm_setting(
    keycloak_running: Started, master: RealmClient, chromium_executable: Path
) -> None:
    composition = keycloak_running.composition
    token = breakglass(master)
    login_url = f"{app.app_origin(composition)}/api/auth/login?return_to=%2F"
    seen: dict[bool, tuple[int, str, bool]] = {}
    with sync_playwright() as playwright:
        browser = launch(playwright, chromium_executable, composition)
        previous = set_realm(master, token, resetPasswordAllowed=False)
        try:
            for allowed in (False, True):
                set_realm(master, token, resetPasswordAllowed=allowed)
                page = new_page(browser)
                page.goto(login_url, wait_until="networkidle")
                form = page.locator("#kc-form-login").count()
                text = accounts.visible_text(page.content())
                link = page.locator("a", has_text=RESET_TEXTS[0])
                clicked = False
                if link.count() == 1 and link.is_visible():
                    link.click()
                    wait(page)
                    clicked = "reset-credentials" in page.url
                seen[allowed] = (form, text, clicked)
                page.context.close()
        finally:
            set_realm(master, token, **previous)
            browser.close()
    form, text, _ = seen[False]
    assert form == 1, "the false side must show the form (a blank page cannot pass)"
    assert [phrase for phrase in RESET_TEXTS if phrase in text] == []
    form, text, clicked = seen[True]
    assert form == 1 and RESET_TEXTS[0] in text and clicked


# K-06 ---------------------------------------------------------------------------------------


def test_k06_capture_refuses_unmasked_secrets_and_empty_masks(walk: Walk) -> None:
    assert "not masked: capture stopped" in walk.unmasked_refused
    assert "matches no element: capture stopped" in walk.empty_mask_refused
    assert walk.unmasked is not None
    assert images.qr_finder_triples(walk.unmasked.read_bytes()), "contrast: QR not detected"
    for path in walk.screenshots:
        assert images.qr_finder_triples(path.read_bytes()) == [], path.name


def test_k06_written_evidence_holds_no_run_secret(walk: Walk, shots_dir: Path) -> None:
    forms = [form for raw in walk.run_secrets for form in accounts.secret_forms(raw).values()]
    for path in sorted(shots_dir.rglob("*")):
        if path.is_file():
            content = path.read_bytes().decode("latin-1").casefold()
            assert [f for f in forms if f and f.casefold() in content] == [], path.name


# K-07 and ADR-0003-C58 ----------------------------------------------------------------------


def test_k07_screenshots_of_every_state_at_both_widths(walk: Walk) -> None:
    names = sorted(path.name for path in walk.screenshots)
    expected = sorted(
        f"{state}-{width}.png"
        for state in ("login", "mfa-enrolment", "required-password", "mfa-code", "error")
        for width in cap.WIDTHS
    )
    assert names == expected


def test_c58_every_listed_hook_is_rendered_by_the_five_page_states(walk: Walk) -> None:
    listings = t3.latest_entry_listings(tc.REVIEW_RECORD.read_text(encoding="utf-8"))
    assert listings.hooks, "the latest review entry lists no hook"
    assert walk.hooks_missing == []


# QA (EKO-2-03) ------------------------------------------------------------------------------
# The developer's K-04 frame check reads the panel's colour, mark and wordmark on the other page
# states but not their geometry, and its heading/lead checks read the heading's own pseudo-
# elements, the main header's `::after` and the markup only. These close both gaps.

OTHER_STATES = ("mfa-enrolment", "required-password", "mfa-code", "mfa-code-error", "error")
SIGN_IN_STATES = ("login", "login-error", "lockout")


def test_qa_k04_every_page_state_has_the_two_panel_geometry_at_1280(walk: Walk) -> None:
    """DoD 5 / K-04: the OTP, enrolment, update-password and error pages render in the same
    two-panel frame as sign-in: panel left of the form column, overlapping it vertically."""
    for state in (*SIGN_IN_STATES, *OTHER_STATES):
        seen = walk.seen[state]
        assert seen["viewport"] == 1280, state
        found = [
            item
            for item in cap.wide_findings(state, seen)
            if item != f"{state}: the claim is not visible"
        ]
        assert found == [], found


def test_qa_k04_k05_stylesheet_text_carries_no_heading_lead_or_reset_text_off_sign_in(
    walk: Walk,
) -> None:
    """K-04: "Witaj ponownie" is the heading's markup text only, never generated by CSS on any
    page; the lead is generated exactly once on the sign-in states and nowhere else. K-05: no
    page generates a reset text or a P2 demo text. Contrast: sign-in versus the OTP code page,
    only the flow step changed: the lead present on the first, absent on the second."""
    banned = (*RESET_TEXTS, *P2_OTP_TEXTS, *t3.DEMO_VALUES)
    for state in (*SIGN_IN_STATES, *OTHER_STATES):
        texts = cap.generated_texts(walk.seen[state])
        assert {"eko", "crm"} <= set(texts), (state, texts)
        assert [text for text in texts if t3.HEADING in text] == [], (state, texts)
        wanted = 1 if state in SIGN_IN_STATES else 0
        assert [text for text in texts if t3.LEAD in text or "Eko CRM" in text] == (
            [t3.LEAD] * wanted
        ), (state, texts)
        assert [text for text in texts for phrase in banned if phrase in text] == [], (
            state,
            texts,
        )


def test_qa_k03_dark_scheme_paints_every_element_as_the_light_run(walk: Walk) -> None:
    """K-03 (G-6 A): under a dark operating-system scheme every rendered element of the sign-in
    page has the light run's colours, not only the sampled frame elements. Contrast premise:
    both runs saw the same rendered elements."""
    light, dark = walk.light["palette"], walk.dark["palette"]
    assert len(light) == len(dark) and len(light) > 20, (len(light), len(dark))
    differing = [(a, b) for a, b in zip(light, dark, strict=True) if a != b]
    assert differing == [], differing[:5]


# Fix round 1 -------------------------------------------------------------------------------


ALERT_STATES = ("login-error", "lockout", "mfa-enrolment", "required-password", "mfa-code-error")


def test_r01_dark_scheme_paints_the_alert_bearing_states_as_the_light_run(walk: Walk) -> None:
    """R-01 (G-6 A): on every state that shows a Keycloak message, the dark operating-system
    scheme paints every element as the light scheme does, the alerts included."""
    assert sorted(walk.schemes) == sorted(ALERT_STATES)
    differing: dict[str, list[tuple[str, str]]] = {}
    for state, (light, dark) in walk.schemes.items():
        assert len(light) == len(dark) and len(light) > 20, (state, len(light), len(dark))
        pairs = [(a, b) for a, b in zip(light, dark, strict=True) if a != b]
        if pairs:
            differing[state] = pairs[:3]
    assert differing == {}
    # Premise: the states with a warning or danger alert were really walked.
    assert "pf-v5-c-alert" in walk.documents["mfa-enrolment"]
    assert "pf-v5-c-alert" in walk.documents["required-password"]


def test_r04_in_field_controls_never_cover_the_input_text(walk: Walk) -> None:
    """R-04: every input with an in-field control keeps its text, and its status icon, clear
    of the control at 390 px (a long revealed password; a refused confirmation)."""
    assert sorted(walk.clearance) == sorted(
        [
            "required-password password-new",
            "required-password password-confirm",
            "required-password mismatch",
            "mfa-code kc-attempted-username",
        ]
    )
    assert {key: found for key, found in walk.clearance.items() if found} == {}
