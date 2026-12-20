"""EKO-2-04 K-01: only the four dark-scheme component resets leave the stylesheet.

The stylesheet at the head equals the stylesheet at the base (the merge-base with `main`)
minus exactly four rules, each identified by selector and full declaration list; every other
rule, at-rule and media block keeps its declarations and order; only the G-1 comment changes;
the charset, the encoding and the line endings stay. The live comparison is bound to this
change set (open while the base still holds the four rules) and is inert once merged; its rule
is exercised by fixtures built from a pinned copy of the base (7892459), never the live base.
"""

import subprocess
from pathlib import Path

import pytest

from tests.static.test_k07_changeset import merge_base
from tests.support import eko204_stylesheet as s
from tests.support.repo import REPO_ROOT, git

BASE_FIXTURE = Path(__file__).parent / "fixtures" / "eko204" / "eko-crm.base.css"
OLD_COMMENT_LINE = (
    "   component values too (alert colours and backgrounds, button, field and input-group values;"
)
NEW_COMMENT_LINE = "   component values too (alert colours and backgrounds, the form's helper text;"
TWIN_367 = ".pf-v5-c-login .pf-v5-c-input-group {\n    position: relative;\n}\n\n"


def pinned_base() -> str:
    """The base stylesheet as Git stores it (LF), whatever the checkout's line endings."""
    return BASE_FIXTURE.read_bytes().decode("utf-8").replace("\r\n", "\n")


def block(selector: str) -> str:
    """The source text of one removed block, with the blank line that follows it."""
    source = s.REMOVED_SOURCE.strip("\n") + "\n"
    start = source.index(selector + " {\n")
    end = source.index("\n}\n", start) + 3
    return source[start:end] + "\n"


BUTTON, FORM_CONTROL, INPUT_GROUP, LOGIN_MAIN = (rule.prelude for rule in s.REMOVED)


def remove(text: str, *selectors: str) -> str:
    for selector in selectors:
        assert block(selector) in text, selector
        text = text.replace(block(selector), "", 1)
    return text


def amend_comment(text: str) -> str:
    assert OLD_COMMENT_LINE in text
    return text.replace(OLD_COMMENT_LINE, NEW_COMMENT_LINE, 1)


def expected_head(base: str) -> str:
    return amend_comment(remove(base, BUTTON, FORM_CONTROL, INPUT_GROUP, LOGIN_MAIN))


def findings(base: str, head: str) -> list[str]:
    return s.rule_set_findings(base.encode("utf-8"), head.encode("utf-8"))


# The live comparison ------------------------------------------------------------------------


def stored_bytes(path: str) -> bytes:
    """The working-tree file as Git would store it: CRLF normalised only where the path's
    attributes make it text (as `git add` does on a Windows checkout)."""
    data = (REPO_ROOT / path).read_bytes()
    attributes = git("check-attr", "text", "eol", "--", path)
    text = "text: set" in attributes or "text: auto" in attributes
    if text and "eol: crlf" not in attributes:
        return data.replace(b"\r\n", b"\n")
    return data


def at_base_bytes(path: str) -> bytes | None:
    result = subprocess.run(
        ["git", "show", f"{merge_base()}:{path}"], cwd=REPO_ROOT, capture_output=True
    )
    return result.stdout if result.returncode == 0 else None


def test_k01_the_head_is_the_base_minus_exactly_the_four_resets() -> None:
    base = at_base_bytes(s.STYLESHEET)
    if not s.change_set_open(base):
        return
    assert base is not None
    assert s.rule_set_findings(base, stored_bytes(s.STYLESHEET)) == []


# Fixtures on the pinned base ----------------------------------------------------------------


def test_k01_premise_the_pinned_base_holds_the_four_rules_and_their_twins() -> None:
    parsed = s.parse(pinned_base())
    assert parsed.problems == []
    assert all(rule in parsed.items for rule in s.REMOVED)
    preludes = [item.prelude for item in parsed.items]
    # Twins: 306/499, 367/513 and the alert's 429/444 share selectors; the button reset's
    # selector is its own (the primary button's rule at 400 is `.pf-m-primary`).
    for selector in (FORM_CONTROL, INPUT_GROUP, ".pf-v5-c-login .pf-v5-c-alert"):
        assert preludes.count(selector) == 2, selector
    assert preludes.count(BUTTON) == 1
    assert parsed.items[0] == s.Item((), s.CHARSET, (), True)


def test_k01_the_expected_removal_passes() -> None:
    base = pinned_base()
    assert findings(base, expected_head(base)) == []


def test_k01_contrast_removing_the_367_twin_instead_of_513_is_named() -> None:
    base = pinned_base()
    assert TWIN_367 in base
    swapped = amend_comment(remove(base, BUTTON, FORM_CONTROL, LOGIN_MAIN).replace(TWIN_367, "", 1))
    found = findings(base, swapped)
    still = [item for item in found if item.startswith("still present: ")]
    changed = [item for item in found if item.startswith("changed: ")]
    assert len(still) == 1 and INPUT_GROUP in still[0], found
    assert "--pf-v5-c-input-group__item--BorderLeftWidth: initial" in still[0], found
    assert len(changed) == 1 and "{ position: relative; ... }" in changed[0], found


@pytest.mark.parametrize("twin", ["306", "429"])
def test_k01_a_retained_twin_removed_is_named(twin: str) -> None:
    base = pinned_base()
    head = expected_head(base)
    sources = {
        "306": ".pf-v5-c-login .pf-v5-c-form-control {\n    min-height: 48px;",
        "429": ".pf-v5-c-login .pf-v5-c-alert {\n    border-radius: 7px;",
    }
    start = head.index(sources[twin])
    end = head.index("}\n", start) + 3
    found = findings(base, head[:start] + head[end:])
    assert len(found) == 1 and found[0].startswith("removed: "), found


@pytest.mark.parametrize("kept", [BUTTON, FORM_CONTROL, INPUT_GROUP, LOGIN_MAIN])
def test_k01_one_of_the_four_kept_is_named(kept: str) -> None:
    base = pinned_base()
    others = [rule.prelude for rule in s.REMOVED if rule.prelude != kept]
    found = findings(base, amend_comment(remove(base, *others)))
    assert len(found) == 1 and found[0].startswith(f"still present: {kept} {{"), found


def test_k01_no_removal_reports_four_rules_still_present() -> None:
    base = pinned_base()
    found = findings(base, amend_comment(base))
    assert [item for item in found if item.startswith("still present: ")] == [
        f"still present: {rule.label()}" for rule in s.REMOVED
    ]
    assert len(found) == 4, found


FORM_END = "success-color--200);\n}\n\n"
QR_START = (
    "/* keycloak.v2 drops the QR code's frame under a dark scheme; it keeps its light frame. */\n"
    ".pf-v5-c-login .kc-qr-code img {\n"
    "    border: 2px solid var(--pf-v5-global--BorderColor--100);\n"
)


@pytest.mark.parametrize("neighbour", ["form", "qr"])
def test_k01_a_deletion_that_takes_a_neighbouring_brace_is_named(neighbour: str) -> None:
    """(limit) The login-main deletion also takes the form rule's closing brace, or runs on
    into the QR rule and leaves its closing brace behind."""
    base = pinned_base()
    three = amend_comment(remove(base, BUTTON, FORM_CONTROL, INPUT_GROUP))
    if neighbour == "form":
        sloppy = FORM_END + block(LOGIN_MAIN)
        assert sloppy in three
        broken = three.replace(sloppy, "success-color--200);\n\n", 1)
    else:
        sloppy = block(LOGIN_MAIN) + QR_START
        assert sloppy in three
        broken = three.replace(sloppy, "", 1)
    found = findings(base, broken)
    assert [item for item in found if "unbalanced" in item or "outside any rule" in item], found


def test_k01_retained_rules_reordered_are_named() -> None:
    base = pinned_base()
    head = expected_head(base)
    form = (
        ".pf-v5-c-login .pf-v5-c-form {\n"
        "    --pf-v5-c-form__helper-text--m-success--Color: "
        "var(--pf-v5-global--success-color--200);\n}\n\n"
    )
    link = ".pf-v5-c-login a {\n    color: var(--eko-forest);\n}\n\n"
    assert form in head and link in head
    swapped = head.replace(form, "", 1).replace(link, link + form, 1)
    found = findings(base, swapped)
    assert len(found) == 1 and found[0].startswith("order changed from: "), found


def test_k01_a_changed_declaration_of_a_retained_rule_is_named() -> None:
    base = pinned_base()
    assert expected_head(base).count("font-size: 13px;") == 1
    head = expected_head(base).replace("font-size: 13px;", "font-size: 14px;", 1)
    found = findings(base, head)
    assert found == [
        "changed: .pf-v5-c-login .pf-v5-c-alert { border-radius: 7px; ... } (3 declarations)"
    ], found


def test_k01_a_media_block_rule_changed_is_named_with_its_context() -> None:
    base = pinned_base()
    head = expected_head(base)
    target = "min-height: 600px;"
    assert head.count(target) == 1
    found = findings(base, head.replace(target, "min-height: 601px;"))
    assert len(found) == 1 and found[0].startswith("changed: @media (max-width: 1000px) >"), found


@pytest.mark.parametrize(
    ("variant", "expected"),
    [
        ("crlf", "stylesheet: line endings LF at the base, CRLF at the head"),
        ("bom", "stylesheet: byte-order mark added or removed"),
        ("charset", f"stylesheet: {s.CHARSET} is no longer the first statement"),
    ],
)
def test_k01_charset_encoding_and_line_endings_stay(variant: str, expected: str) -> None:
    base = pinned_base()
    head = expected_head(base).encode("utf-8")
    if variant == "crlf":
        head = head.replace(b"\n", b"\r\n")
    elif variant == "bom":
        head = b"\xef\xbb\xbf" + head
    else:
        head = head.replace(s.CHARSET.encode() + b"\n", b"", 1)
    assert expected in s.rule_set_findings(base.encode("utf-8"), head)


def test_k01_a_non_utf8_head_is_named() -> None:
    base = pinned_base()
    head = expected_head(base).encode("utf-8").replace("ę".encode(), b"\xea", 1)
    assert "ę".encode() in expected_head(base).encode("utf-8")
    assert s.rule_set_findings(base.encode("utf-8"), head) == ["stylesheet: the head is not UTF-8"]


def test_k01_only_the_g1_comment_may_change() -> None:
    base = pinned_base()
    head = expected_head(base)
    other = head.replace(
        "/* keycloak.v2 drops the QR code's frame", "/* keycloak.v2 removes the QR code's frame", 1
    )
    assert other != head
    assert [item for item in findings(base, other) if item.startswith("comment changed")] != []
    unamended = remove(base, BUTTON, FORM_CONTROL, INPUT_GROUP, LOGIN_MAIN)
    assert findings(base, unamended) == [
        "the reset comment still names removed resets: ['button', 'field', 'input-group']"
    ]


# Inert once merged: the open-ness rule on both bases, from literal stylesheets ---------------


def test_k01_the_live_comparison_is_open_on_the_pre_merge_base_and_inert_after() -> None:
    base = pinned_base()
    assert s.change_set_open(base.encode("utf-8"))
    assert s.change_set_open(base.replace("\n", "\r\n").encode("utf-8"))
    assert not s.change_set_open(expected_head(base).encode("utf-8"))
    # Any one of the four already gone from the base: no longer this change set.
    assert not s.change_set_open(remove(base, LOGIN_MAIN).encode("utf-8"))
    assert not s.change_set_open(None)


# R-04 (review 1): a retained rule duplicated is named as added, wherever it lands ----------

LINK_RULE = ".pf-v5-c-login a {\n    color: var(--eko-forest);\n}\n"
LINK_LABEL = ".pf-v5-c-login a { color: var(--eko-forest); ... } (1 declarations)"


def test_k01_a_retained_rule_duplicated_at_the_end_is_named_as_added() -> None:
    base = pinned_base()
    head = expected_head(base)
    assert head.count(LINK_RULE) == 1
    assert findings(base, head + "\n" + LINK_RULE) == [f"added: {LINK_LABEL}"]


def test_k01_a_retained_rule_duplicated_mid_file_is_named_as_added() -> None:
    base = pinned_base()
    head = expected_head(base)
    anchor = "/* keycloak.v2 drops the QR code's frame"
    assert head.count(anchor) == 1
    duplicated = head.replace(anchor, LINK_RULE + "\n" + anchor, 1)
    assert findings(base, duplicated) == [f"added: {LINK_LABEL}"]
