"""EKO-2-04 against the running composition: screenshots of the EKO-2-03 states, both schemes.

- Warm-up (F-1, C-8): before the first compared capture of each state, one capture of that
  state is taken at both widths and discarded without being compared; the first capture of a
  page at 1280 px paints the landscape picture differently. Base and head runs do it alike.
- K-03: on the image the composition builds from this tree, each EKO-2-03 screenshot state
  (sign-in, OTP enrolment, update password, OTP code, error; 1280 and 390 px, the same masks)
  is captured under the light scheme and then, on the same page and flow state, under a dark
  operating-system scheme; each pair must hold the same pixels (decoded RGBA, equal size) within
  the per-channel tolerance `eko204_pixels.TOLERANCE` (F-3, C-10 A). The
  enrolment page's authenticator-app list stays unmasked here.
- K-04: the light captures equal those of a same-host capture of the base image, given by
  EKO204_BASE_CAPTURES (a directory an earlier run of this file wrote on the base tree), within
  the same tolerance. The enrolment page's authenticator-app list (F-2, C-9, C-12) is masked by
  its element's measured rectangle at each width, recorded in `app-list.json`; the run stops if
  that element is missing or empty. The base captures against the committed EKO-2-03 images is
  recorded in the EKO-2-04 README only and judged by no test (C-11 A: those 1280 images were
  first captures, F-1).
  Without a base capture the comparison is reported as not checked (skipped), never as passed.

Captures go to EKO204_CAPTURE_DIR when set, otherwise to a temporary directory; they are not
evidence by themselves and are not committed. The accounts are EKO-2-03's invented ones, so the
states render as in `docs/evidence/EKO-2-03/` (ADR-0005).
"""

import json
import math
import os
import re
import secrets
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, sync_playwright

from tests.runtime import eko201_login as app
from tests.runtime import eko203_capture as cap
from tests.runtime.conftest import Started
from tests.runtime.keycloak_client import RealmClient
from tests.runtime.test_eko203_sign_in_look import (
    ACCOUNTS,
    breakglass,
    ensure_account,
    launch,
    new_page,
    set_realm,
    submit,
    wait,
)
from tests.support import eko203_images as images
from tests.support import eko204_pixels as px
from tests.support import totp

pytestmark = pytest.mark.runtime

# F-2 (C-9): the element whose order Keycloak varies per page load; masked only across runs.
APP_LIST = "#kc-totp-supported-apps"
RECTS_FILE = "app-list.json"

STATES = ("login", "mfa-enrolment", "required-password", "mfa-code", "error")
NAMES = sorted(f"{state}-{width}.png" for state in STATES for width in cap.WIDTHS)


@dataclass
class Captures:
    light: Path
    dark: Path
    # The same state under the light scheme again after the dark capture: a difference between
    # `light` and `relight` is capture variance on this host, not the scheme (diagnostic only).
    relight: Path
    # Discarded warm-up captures (F-1): written here, never compared, deleted at once.
    warmup: Path
    # F-2: the app list's rectangle per capture file name, in page pixels.
    rects: dict[str, px.Rect] = field(default_factory=dict)
    written: dict[str, list[Path]] = field(default_factory=dict)
    run_secrets: list[str] = field(default_factory=list)


def remove_otp(master: RealmClient, token: str, username: str) -> None:
    """The invented account's OTP credentials, so its next sign-in enrols again (the walk of
    `test_eko203_sign_in_look.py` may already have enrolled it in this session)."""
    found = master.admin_json(
        token, "GET", "users", params={"username": username, "exact": "true"}, realm="eko"
    )
    if not found:
        return
    user_id = found[0]["id"]
    for credential in master.admin_json(token, "GET", f"users/{user_id}/credentials", realm="eko"):
        if credential.get("type") == "otp":
            deleted = master.admin(
                token, "DELETE", f"users/{user_id}/credentials/{credential['id']}", realm="eko"
            )
            assert deleted.status_code == 204, deleted.status_code


def app_list_rects(captures: Captures, page: Page) -> None:
    """The authenticator-app list's rectangle at each width; stops when it matches nothing."""
    size = page.viewport_size
    try:
        for width in cap.WIDTHS:
            page.set_viewport_size({"width": width, "height": 900 if width > 760 else 844})
            found = page.locator(APP_LIST)
            if found.count() != 1:
                raise AssertionError("the app-list mask matches no element: capture stopped")
            box = found.bounding_box()
            if box is None or box["width"] <= 0 or box["height"] <= 0:
                raise AssertionError("the app-list mask element is not rendered: capture stopped")
            scroll = page.evaluate("[window.scrollX, window.scrollY]")
            left, top = box["x"] + scroll[0], box["y"] + scroll[1]
            captures.rects[f"mfa-enrolment-{width}.png"] = (
                math.floor(left),
                math.floor(top),
                math.ceil(left + box["width"]),
                math.ceil(top + box["height"]),
            )
    finally:
        if size is not None:
            page.set_viewport_size(size)


def shoot_both(captures: Captures, state: str, page: Page, masks: Any = None) -> None:
    """A discarded warm-up, then light at both widths, the same page under a dark scheme, then
    light again."""
    for discarded in cap.MaskedCapture(captures.warmup).shoot(state, page, masks=masks):
        discarded.unlink()
    light = cap.MaskedCapture(captures.light).shoot(state, page, masks=masks)
    page.emulate_media(color_scheme="dark")
    page.wait_for_function(f"document.documentElement.classList.contains('{cap.DARK_CLASS}')")
    dark = cap.MaskedCapture(captures.dark).shoot(state, page, masks=masks)
    page.emulate_media(color_scheme="light")
    page.wait_for_function(f"!document.documentElement.classList.contains('{cap.DARK_CLASS}')")
    relight = cap.MaskedCapture(captures.relight).shoot(state, page, masks=masks)
    captures.written[state] = [*light, *dark, *relight]


@pytest.fixture(scope="module")
def master(keycloak_running: Started) -> Iterator[RealmClient]:
    client = RealmClient(keycloak_running.composition, "master")
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="module")
def captures(
    keycloak_running: Started,
    master: RealmClient,
    chromium_executable: Path,
    tmp_path_factory: pytest.TempPathFactory,
) -> Captures:
    composition = keycloak_running.composition
    chosen = os.environ.get("EKO204_CAPTURE_DIR")
    root = Path(chosen) if chosen else tmp_path_factory.mktemp("eko204-captures")
    result = Captures(
        root / "light", root / "dark", root / "relight", tmp_path_factory.mktemp("eko204-warmup")
    )
    for directory in (result.light, result.dark, result.relight):
        directory.mkdir(parents=True, exist_ok=True)
        assert not list(directory.glob("*.png")), f"{directory} already holds captures"
    token = breakglass(master)
    password = "synthetic-" + secrets.token_urlsafe(24)
    updated = "synthetic-" + secrets.token_urlsafe(24)
    result.run_secrets += [password, updated]
    ensure_account(master, token, "required", password, temporary=True)
    remove_otp(master, token, ACCOUNTS["required"])
    login_url = f"{app.app_origin(composition)}/api/auth/login?return_to=%2F"
    previous = set_realm(master, token, resetPasswordAllowed=False)
    try:
        with sync_playwright() as playwright:
            browser = launch(playwright, chromium_executable, composition)
            try:
                page = new_page(browser)
                page.goto(login_url, wait_until="networkidle")
                shoot_both(result, "login", page)
                page.context.close()

                page = new_page(browser)
                page.goto(login_url, wait_until="networkidle")
                page.fill("#username", ACCOUNTS["required"])
                page.fill("#password", password)
                page.click("#kc-login")
                wait(page)
                raw = page.locator("#totpSecret").input_value()
                result.run_secrets.append(raw)
                app_list_rects(result, page)
                shoot_both(result, "mfa-enrolment", page, [page.locator("#kc-totp-secret-qr-code")])
                page.fill("#totp", totp.totp(totp.keycloak_key(raw), totp.time_step()))
                page.fill("#userLabel", "eko204-required-device")
                submit(page)
                shoot_both(result, "required-password", page)
                page.fill("#password-new", updated)
                page.fill("#password-confirm", updated)
                submit(page)
                page.context.close()

                page = new_page(browser)
                page.goto(login_url, wait_until="networkidle")
                page.fill("#username", ACCOUNTS["required"])
                page.fill("#password", updated)
                page.click("#kc-login")
                wait(page)
                shoot_both(result, "mfa-code", page)
                page.context.close()

                page = new_page(browser)
                page.goto(login_url, wait_until="networkidle")
                refused = re.sub(
                    r"redirect_uri=[^&]+",
                    "redirect_uri=https%3A%2F%2Finvalid.example%2Fcb",
                    page.url,
                )
                assert refused != page.url, "premise: the login URL names a redirect_uri"
                page.goto(refused, wait_until="networkidle")
                shoot_both(result, "error", page)
                page.context.close()
            finally:
                browser.close()
    finally:
        fresh = breakglass(master)
        set_realm(master, fresh, **previous)
        remove_otp(master, fresh, ACCOUNTS["required"])
    (root / RECTS_FILE).write_text(json.dumps(result.rects, indent=2), encoding="utf-8")
    return result


def written_names(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.glob("*.png"))


def test_k03_every_state_was_captured_in_both_schemes_without_a_secret(
    captures: Captures,
) -> None:
    assert written_names(captures.light) == NAMES
    assert written_names(captures.dark) == NAMES
    for directory in (captures.light, captures.dark):
        for name in NAMES:
            data = (directory / name).read_bytes()
            assert images.qr_finder_triples(data) == [], (directory.name, name)
            text = data.decode("latin-1")
            assert [value for value in captures.run_secrets if value in text] == [], name


def test_k03_dark_scheme_captures_equal_the_light_ones(captures: Captures) -> None:
    differing = {
        name: found
        for name, found in px.compare_directories(captures.light, captures.dark, NAMES).items()
        if found is not None
    }
    variance = {
        name: found
        for name, found in px.compare_directories(captures.light, captures.relight, NAMES).items()
        if found is not None
    }
    assert differing == {}, f"light vs dark {differing}; light vs light again {variance}"


def test_k03_warm_up_captures_were_discarded_and_the_app_list_measured(
    captures: Captures,
) -> None:
    assert list(captures.warmup.glob("*.png")) == []
    assert sorted(captures.rects) == ["mfa-enrolment-1280.png", "mfa-enrolment-390.png"]


def base_root() -> Path:
    chosen = os.environ.get("EKO204_BASE_CAPTURES")
    if not chosen:
        pytest.skip("K-04 not checked: EKO204_BASE_CAPTURES names no same-host base capture")
    return Path(chosen)


def recorded_rects(root: Path) -> dict[str, px.Rect]:
    loaded = json.loads((root / RECTS_FILE).read_text(encoding="utf-8"))
    rects = {name: (int(r[0]), int(r[1]), int(r[2]), int(r[3])) for name, r in loaded.items()}
    assert sorted(rects) == ["mfa-enrolment-1280.png", "mfa-enrolment-390.png"], rects
    return rects


def cross_run_masks(*runs: dict[str, px.Rect]) -> dict[str, list[px.Rect]]:
    """Per file, the app-list rectangle of every run compared (only the enrolment page)."""
    masks: dict[str, list[px.Rect]] = {}
    for rects in runs:
        for name, rect in rects.items():
            masks.setdefault(name, []).append(rect)
    return masks


def test_k04_light_captures_equal_the_same_host_base_captures(captures: Captures) -> None:
    root = base_root()
    base = root / "light"
    assert written_names(base) == NAMES, "the base capture is incomplete"
    assert base.resolve() != captures.light.resolve(), "the base capture is this run's own"
    masks = cross_run_masks(recorded_rects(root), captures.rects)
    differing = {
        name: found
        for name, found in px.compare_directories(base, captures.light, NAMES, masks).items()
        if found is not None
    }
    assert differing == {}
