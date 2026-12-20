"""EKO-2-04 K-05: a new review entry describes the stylesheet after the removal; every
earlier entry is unchanged (ADR-0003-C31 append-only, C58 listings in the latest entry).

- The record up to and including the 2026-12-17 entry is byte-identical to the base (pinned
  by its SHA-256, LF line ends), and a later-dated entry follows it.
- That entry's dark-scheme bullet lists the retained component resets (alert, form, QR frame)
  and the four removed ones by selector.
- The C31 and C58 checks of the latest entry pass (`test_eko201_k07_theme.py`,
  `test_eko203_k01_theme_content.py`); they are run here on the record as it is too, so this
  file alone shows the new entry restates the full listings.
"""

from pathlib import Path

import pytest

from tests.static.test_eko204_k01_rule_set import at_base_bytes
from tests.support import eko203_theme as t3
from tests.support import eko204_stylesheet as s
from tests.support import theme_checks as tc


@pytest.fixture
def record() -> str:
    return tc.REVIEW_RECORD.read_text(encoding="utf-8")


def prior_entry(record: str) -> s.Entry:
    _, found = s.entries(record)
    [entry] = [entry for entry in found if entry.heading == s.PRIOR_ENTRY]
    return entry


def test_k05_a_new_entry_follows_the_unchanged_record(record: str) -> None:
    assert s.review_entry_findings(record) == []
    entry = s.task_entry(record)
    assert entry is not None
    assert tc.ENTRY.match(entry.heading) is not None


def test_k05_crlf_and_lf_records_read_the_same(record: str) -> None:
    lf = record.replace("\r\n", "\n")
    assert s.review_entry_findings(lf.replace("\n", "\r\n")) == s.review_entry_findings(lf)


def test_k05_the_latest_entry_restates_the_c31_and_c58_listings(record: str) -> None:
    theme = tc.repository_theme()
    dockerfile = tc.DOCKERFILE.read_text(encoding="utf-8")
    assert tc.review_violations(theme, dockerfile, record) == []
    assert t3.generated_text_findings(theme, record) == []
    assert t3.hook_listing_findings(theme, record) == []


# R-01 (review 1): the hook-set claim is about this change only, so it is bound to the change
# set like the live K-01/K-06 checks (open while the base still holds the four removed rules)
# and is inert once merged; a later theme task may drop one of these hooks with its own entry.
RETAINED_HOOKS = (".login-pf", ".pf-v5-c-button", ".pf-v5-c-form-control", ".pf-v5-c-input-group")
BASE_FIXTURE = Path(__file__).parent / "fixtures" / "eko204" / "eko-crm.base.css"


def hook_set_findings(base_stylesheet: bytes | None, theme: dict[str, bytes]) -> list[str] | None:
    """Every hook the four removed rules named and a retained rule still names; None (not
    checked) once the change set is merged."""
    if not s.change_set_open(base_stylesheet):
        return None
    named = t3.stylesheet_hooks(theme)
    return [
        f"hook {hook}: no longer named by any rule" for hook in RETAINED_HOOKS if hook not in named
    ]


def test_k05_the_hook_set_is_unchanged_by_this_change() -> None:
    found = hook_set_findings(at_base_bytes(s.STYLESHEET), tc.repository_theme())
    assert found in (None, [])


def merged_stylesheet() -> bytes:
    """The base with the login-main rule gone: no longer this change set's base."""
    pre = BASE_FIXTURE.read_bytes().replace(b"\r\n", b"\n")
    start = pre.index(b".login-pf .pf-v5-c-login {")
    return pre[:start] + pre[pre.index(b"}\n", start) + 2 :]


def test_k05_the_hook_set_check_is_open_before_the_merge_and_inert_after() -> None:
    pre = BASE_FIXTURE.read_bytes().replace(b"\r\n", b"\n")
    theme = tc.repository_theme()
    css = "login/resources/css/eko-crm.css"
    dropped = {**theme, css: b".login-pf .pf-v5-c-form-control { color: red; }\n"}
    assert hook_set_findings(pre, theme) == []
    assert hook_set_findings(pre, dropped) == [
        "hook .pf-v5-c-button: no longer named by any rule",
        "hook .pf-v5-c-input-group: no longer named by any rule",
    ]
    assert hook_set_findings(merged_stylesheet(), dropped) is None
    assert hook_set_findings(None, dropped) is None


def test_k05_contrast_the_2026_12_17_entry_fails_the_dark_scheme_check(record: str) -> None:
    found = s.dark_scheme_findings(prior_entry(record))
    assert any("retained resets listed" in item for item in found), found
    assert any("removed resets listed" in item for item in found), found


def test_k05_editing_the_2026_12_17_entry_in_place_fails(record: str) -> None:
    text = record.replace("\r\n", "\n")
    prefix = s.prior_prefix(text)
    assert prefix is not None
    edited_prefix = prefix.replace(
        "(`.pf-v5-c-login <component>`", "(`.pf-v5-c-login .pf-v5-c-alert`", 1
    )
    assert edited_prefix != prefix
    edited = text.replace(prefix, edited_prefix, 1)
    assert "identity/theme-review.md: text up to the 2026-12-17 entry changed" in (
        s.review_entry_findings(edited)
    )


def test_k05_a_new_entry_copying_the_old_dark_scheme_paragraph_fails(record: str) -> None:
    text = record.replace("\r\n", "\n")
    prefix = s.prior_prefix(text)
    assert prefix is not None
    old = s.bullet(prior_entry(text), s.DARK_BULLET)
    assert old
    copied = prefix + "\n## 2026-12-19 — reviewed against Keycloak 26.8.1\n\n" + old + "\n"
    found = s.review_entry_findings(copied)
    assert any("retained resets listed" in item for item in found), found
    assert any("removed resets listed" in item for item in found), found


def test_k05_no_new_entry_and_an_undated_successor_are_named(record: str) -> None:
    text = record.replace("\r\n", "\n")
    prefix = s.prior_prefix(text)
    assert prefix is not None
    assert "identity/theme-review.md: no entry after 2026-12-17" in s.review_entry_findings(prefix)
    entry = s.task_entry(text)
    assert entry is not None
    same_day = (
        prefix
        + "\n"
        + "\n".join(["## 2026-12-17 — reviewed against Keycloak 26.8.1", *entry.lines[1:]])
    )
    assert any("not dated after 2026-12-17" in item for item in s.review_entry_findings(same_day))


def test_k05_a_removed_reset_listed_as_retained_is_named(record: str) -> None:
    entry = s.task_entry(record)
    assert entry is not None
    swapped = s.Entry(
        entry.heading,
        [
            line.replace("`.pf-v5-c-login .pf-v5-c-form`", "`.pf-v5-c-login .pf-v5-c-form-control`")
            for line in entry.lines
        ],
    )
    assert swapped.lines != entry.lines
    assert s.dark_scheme_findings(swapped) != []
