"""EKO-2-04 K-06 (prohibition): nothing outside the stylesheet, the review record, the EKO-2-04
evidence, the tests and the task's bookkeeping changes.

The live check takes the change set against the merge-base (`test_k07_changeset.changed_paths`)
and is active only while this change set is open, i.e. while the base stylesheet still holds the
four removed rules; once merged it is inert. Its rule is a pure function exercised by fixtures
that never read the live base, on both bases. In particular it names any path under
`docs/evidence/EKO-2-03/` (a dated record, never rewritten), every other theme file,
`identity/Dockerfile` (#404), the realm export, the provider, the role-mapping policy and the
bootstrap scripts.
"""

from pathlib import Path

import pytest

from tests.static.test_eko204_k01_rule_set import at_base_bytes
from tests.static.test_k07_changeset import changed_paths
from tests.support import eko204_stylesheet as s
from tests.support import eko204_test_edits as te
from tests.support.repo import REPO_ROOT

BASE_FIXTURE = Path(__file__).parent / "fixtures" / "eko204" / "eko-crm.base.css"
CLEAN = [
    s.STYLESHEET,
    "identity/theme-review.md",
    "docs/evidence/EKO-2-04/README.md",
    "docs/evidence/EKO-2-04/mfa-enrolment-1280.png",
    "backend/tests/static/test_eko204_k06_change_set.py",
    "backend/tests/static/test_eko203_k06_evidence_images.py",
    "tests/doc-checks/EKO-2-04.sh",
    "docs/PLAN.md",
    "docs/cost-register/2026-12-19_EKO-2-04_analysis_analyst_1.json",
]


def test_k06_the_change_set_stays_inside_the_allowed_set() -> None:
    if not s.change_set_open(at_base_bytes(s.STYLESHEET)):
        return
    paths = changed_paths()
    assert s.change_set_findings(paths) == []


def test_k06_the_allowed_set_passes() -> None:
    assert s.change_set_findings(CLEAN) == []


@pytest.mark.parametrize(
    "path",
    [
        "docs/evidence/EKO-2-03/login-1280.png",
        "docs/evidence/EKO-2-03/README.md",
        "identity/Dockerfile",
        "identity/themes/eko-crm/login/theme.properties",
        "identity/themes/eko-crm/login/messages/messages_pl.properties",
        "identity/themes/eko-crm/login/resources/img/mark.png",
        "identity/themes/eko-crm/login/resources/css/other.css",
        "identity/eko-realm.json",
        "identity/provider/src/main/java/X.java",
        "identity/eko-role-mapping-policy.json",
        "scripts/keycloak-bootstrap.sh",
        "scripts/keycloak-bootstrap.py",
        "docs/architecture/capabilities.md",
        "docs/evidence/EKO-2-040/README.md",
        "tests/doc-checks/EKO-2-03.sh",
        "docs/cost-register/2026-12-19_EKO-2-03_fix_reviewer_1.json",
        "compose.yaml",
    ],
)
def test_k06_a_path_outside_the_change_set_is_named(path: str) -> None:
    assert s.change_set_findings([*CLEAN, path]) == [f"{path}: outside the EKO-2-04 change set"]


@pytest.mark.parametrize(
    ("widened", "planted"),
    [
        ("docs/evidence/*", "docs/evidence/EKO-2-03/login-1280.png"),
        ("identity/*", "identity/Dockerfile"),
    ],
)
def test_k06_contrast_a_widened_allowed_set_lets_the_planted_path_through(
    widened: str, planted: str
) -> None:
    """The contrast's premise: with the set widened, the planted path passes, so the exact set
    is what names it (the mutation that must kill the fixture test above)."""
    assert s.change_set_findings([planted]) != []
    assert s.change_set_findings([planted], (*s.ALLOWED, widened)) == []


def test_k06_the_live_check_is_open_on_the_pre_merge_base_and_inert_after() -> None:
    """`change_set_open` on both bases, from literal stylesheets (never the live base)."""
    pre_merge = BASE_FIXTURE.read_bytes().replace(b"\r\n", b"\n")
    start = pre_merge.index(b".login-pf .pf-v5-c-login {")
    end = pre_merge.index(b"}\n", start) + 2
    post_merge = pre_merge[:start] + pre_merge[end:]
    assert s.change_set_open(pre_merge)
    assert not s.change_set_open(post_merge)
    assert not s.change_set_open(None)


# The two allowed edits to EKO-2-03's test files -------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures" / "eko204"
PINNED = {
    te.C58_FILE: FIXTURES / "test_eko203_k01_theme_content.base.txt",
    te.GUARD_FILE: FIXTURES / "test_eko203_k06_evidence_images.base.txt",
}


def pinned(path: str) -> str:
    return PINNED[path].read_bytes().decode("utf-8").replace("\r\n", "\n")


def worktree(path: str) -> str:
    return (REPO_ROOT / path).read_bytes().decode("utf-8").replace("\r\n", "\n")


def test_k06_eko203_test_files_change_only_by_the_two_allowed_edits() -> None:
    if not s.change_set_open(at_base_bytes(s.STYLESHEET)):
        return
    findings: list[str] = []
    for path in changed_paths():
        if te.is_eko203_test_file(path):
            base = at_base_bytes(path)
            head = (REPO_ROOT / path).read_bytes() if (REPO_ROOT / path).is_file() else None
            findings += te.edit_findings(
                path,
                None if base is None else base.decode("utf-8").replace("\r\n", "\n"),
                None if head is None else head.decode("utf-8").replace("\r\n", "\n"),
            )
    assert findings == []


def pinned_edit_findings(base_stylesheet: bytes | None, path: str, head: str) -> list[str] | None:
    """The edits in `head` against the pinned base copy; None (not checked) once the change set
    is merged (R-01, review 1): a later task may edit these files under its own rules."""
    if not s.change_set_open(base_stylesheet):
        return None
    return te.edit_findings(path, pinned(path), head)


@pytest.mark.parametrize("path", [te.C58_FILE, te.GUARD_FILE])
def test_k06_the_edits_made_here_pass_against_the_pinned_base(path: str) -> None:
    found = pinned_edit_findings(at_base_bytes(s.STYLESHEET), path, worktree(path))
    if found is None:
        return
    assert pinned(path) != worktree(path), "premise: the file carries its allowed edit"
    assert found == []


@pytest.mark.parametrize("path", [te.C58_FILE, te.GUARD_FILE])
def test_k06_the_pinned_comparison_is_open_before_the_merge_and_inert_after(path: str) -> None:
    pre = BASE_FIXTURE.read_bytes().replace(b"\r\n", b"\n")
    start = pre.index(b".login-pf .pf-v5-c-login {")
    post = pre[:start] + pre[pre.index(b"}\n", start) + 2 :]
    later = worktree(path).replace("\nimport pytest\n", "\nimport os\nimport pytest\n", 1)
    assert later != worktree(path), "premise: a later task's edit to an existing statement"
    assert pinned_edit_findings(pre, path, later) not in (None, [])
    assert pinned_edit_findings(post, path, later) is None
    assert pinned_edit_findings(None, path, later) is None


def plant_fixed(base: str) -> str:
    """S-1 on the pinned base: both plant steps now plant into the last occurrence."""
    first = (
        "    text = t3.normalised(record).replace(\n"
        '        t3.GENERATED_LISTING, f"{t3.GENERATED_LISTING} `Nieużywany tekst`,", 1\n'
        "    )\n"
    )
    second = (
        "    stale = t3.normalised(record).replace("
        't3.HOOK_LISTING, f"{t3.HOOK_LISTING} `#kc-stale`,", 1)\n'
    )
    assert first in base and second in base
    return base.replace(
        first,
        "    head, listing, tail = t3.normalised(record).rpartition(t3.GENERATED_LISTING)\n"
        '    text = head + listing + " `Nieużywany tekst`," + tail\n',
    ).replace(
        second,
        "    head, listing, tail = t3.normalised(record).rpartition(t3.HOOK_LISTING)\n"
        '    stale = head + listing + " `#kc-stale`," + tail\n',
    )


def test_k06_the_plant_step_edit_passes() -> None:
    base = pinned(te.C58_FILE)
    assert te.edit_findings(te.C58_FILE, base, plant_fixed(base)) == []


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (  # an assert line removed
            "    assert \"listed text 'Nieużywany tekst': not generated by any stylesheet\""
            " in found\n",
            "",
        ),
        (  # an assert relaxed
            '    assert "hook #kc-stale: listed, named by no stylesheet" in',
            '    assert "hook #kc-stale" or',
        ),
    ],
)
def test_k06_a_c58_assert_removed_or_relaxed_is_named(old: str, new: str) -> None:
    fixed = plant_fixed(pinned(te.C58_FILE))
    assert old in fixed
    found = te.edit_findings(te.C58_FILE, pinned(te.C58_FILE), fixed.replace(old, new, 1))
    assert len(found) == 1 and "an assert line of test_c58_" in found[0], found


def test_k06_an_edit_to_another_eko203_test_function_is_named() -> None:
    fixed = plant_fixed(pinned(te.C58_FILE))
    old = "def test_c58_css_escapes_and_alternative_text_are_read() -> None:\n"
    assert old in fixed
    edited = fixed.replace(old, old + "    return\n", 1)
    found = te.edit_findings(te.C58_FILE, pinned(te.C58_FILE), edited)
    assert found == [
        f"{te.C58_FILE}: test_c58_css_escapes_and_alternative_text_are_read changed"
    ], found


def test_k06_a_changed_existing_guard_assertion_is_named_an_addition_is_not() -> None:
    base = pinned(te.GUARD_FILE)
    added = base + "\n\ndef helper() -> None:\n    pass\n"
    assert te.edit_findings(te.GUARD_FILE, base, added) == []
    old = '    assert found, "no evidence image committed (K-07)"\n'
    assert old in base
    relaxed = added.replace(old, "", 1)
    found = te.edit_findings(te.GUARD_FILE, base, relaxed)
    assert len(found) == 1 and "test_k06_evidence_holds_images_and_each_is_a_png" in found[0]


@pytest.mark.parametrize(
    "path",
    [
        "backend/tests/runtime/test_eko203_sign_in_look.py",
        "backend/tests/runtime/eko203_capture.py",
        "backend/tests/support/eko203_theme.py",
        "backend/tests/static/test_eko203_k05_change_set.py",
    ],
)
def test_k06_any_edit_to_another_eko203_test_file_is_named(path: str) -> None:
    assert te.is_eko203_test_file(path)
    assert te.edit_findings(path, "x = 1\n", "x = 2\n") == [
        f"{path}: an EKO-2-03 test file changed"
    ]
    assert te.edit_findings(path, None, "x = 1\n") != []


# R-03 (review 1): a non-assert line outside the plant step is named too -------------------

FIRST, SECOND = te.PLANT_STEP_TESTS


@pytest.mark.parametrize(
    ("old", "new", "function"),
    [
        (  # the computation the assert reads, replaced by a constant
            "    found = t3.generated_text_findings(theme, text)\n",
            "    found = [\"listed text 'Nieużywany tekst': not generated by any stylesheet\"]\n",
            FIRST,
        ),
        (  # an early return before the plant step's assert
            '    stale = head + listing + " `#kc-stale`," + tail\n',
            '    stale = head + listing + " `#kc-stale`," + tail\n    return\n',
            SECOND,
        ),
        (  # an extra statement between the plant step and the assert
            '    text = head + listing + " `Nieużywany tekst`," + tail\n',
            '    text = head + listing + " `Nieużywany tekst`," + tail\n    theme = {}\n',
            FIRST,
        ),
    ],
)
# The plant step's own content is the allowed edit and is not judged here: a plant step that no
# longer plants makes the C58 test's unchanged assert fail on its own (K-06 edge "order").
def test_k06_a_non_plant_non_assert_change_in_a_c58_test_is_named(
    old: str, new: str, function: str
) -> None:
    fixed = plant_fixed(pinned(te.C58_FILE))
    assert fixed.count(old) == 1
    found = te.edit_findings(te.C58_FILE, pinned(te.C58_FILE), fixed.replace(old, new, 1))
    assert found == [f"{te.C58_FILE}: a line other than the plant step of {function} changed"]
