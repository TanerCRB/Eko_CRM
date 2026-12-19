"""EKO-2-03 K-05 (static half): the change alters nothing outside the login theme's look.

- The change set against the base leaves the realm export, the Dockerfile, the provider, the
  role-mapping policy and the bootstrap scripts byte-identical, and every changed path lies in
  the theme directory, the review record, `backend/tests/`, `docs/evidence/EKO-2-03/`, the
  image-rendering script (Q-A7 A) or the task's own process bookkeeping (assumption A-01).
  The live check is active only while this change set is not yet in the base (the base's
  review record has no EKO-2-03 entry), so it is inert once merged; its rule is a pure function
  exercised by fixtures that do not read the live base.
- No shipped theme file holds a P2 demo value or demo-only text.
"""

import fnmatch

import pytest

from tests.static.test_k07_changeset import at_base, changed_paths
from tests.support import eko203_theme as t3
from tests.support import theme_checks as tc

PROTECTED = (
    "identity/eko-realm.json",
    "identity/Dockerfile",
    "identity/provider/*",
    "identity/eko-role-mapping-policy.json",
    "scripts/keycloak-bootstrap.*",
)
ALLOWED = (
    "identity/themes/eko-crm/*",
    "identity/theme-review.md",
    "backend/tests/*",
    "docs/evidence/EKO-2-03/*",
    "scripts/render-login-images.py",
    # A-01: the process's own bookkeeping for this task (plan reservation, cost rows, the
    # leftovers allowance and the gate-1-approved addendum draft); none is product content.
    "docs/PLAN.md",
    ".leftovers-allow",
    "docs/cost-register/*_EKO-2-03_*",
    "docs/architecture/decisions/EKO-2-03-p2-sign-in-look-adr0003-addendum-draft-2026-12-17.md",
)


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def change_set_findings(paths: list[str]) -> list[str]:
    found = [f"{path}: must stay byte-identical" for path in paths if matches(path, PROTECTED)]
    found += [
        f"{path}: outside the EKO-2-03 change set"
        for path in paths
        if not matches(path, PROTECTED) and not matches(path, ALLOWED)
    ]
    return found


def is_eko203_change_set(base_record: str | None) -> bool:
    """Open while the base's review record has no EKO-2-03 entry (inert once merged)."""
    return t3.change_set_open(base_record)


def test_k05_change_set_leaves_realm_image_and_bootstrap_untouched() -> None:
    if not is_eko203_change_set(at_base("identity/theme-review.md")):
        return
    paths = changed_paths()
    assert "identity/theme-review.md" in paths, "premise: this is the EKO-2-03 change set"
    assert change_set_findings(paths) == []


@pytest.mark.parametrize(
    "path",
    [
        "identity/eko-realm.json",
        "identity/Dockerfile",
        "identity/provider/src/main/java/X.java",
        "identity/eko-role-mapping-policy.json",
        "scripts/keycloak-bootstrap.py",
        "scripts/keycloak-bootstrap.sh",
    ],
)
def test_k05_a_changed_protected_file_is_named(path: str) -> None:
    clean = ["identity/theme-review.md", "identity/themes/eko-crm/login/theme.properties"]
    assert change_set_findings(clean) == []
    assert change_set_findings([*clean, path]) == [f"{path}: must stay byte-identical"]


@pytest.mark.parametrize(
    "path",
    [
        "frontend/src/main.tsx",
        "backend/app/main.py",
        "docs/prototype/P2/assets/mark.svg",
        "identity/themes/other/login/theme.properties",
        "docs/evidence/EKO-2-01/README.md",
        "scripts/other.py",
        "compose.yaml",
    ],
)
def test_k05_a_path_outside_the_change_set_is_named(path: str) -> None:
    assert change_set_findings([path]) == [f"{path}: outside the EKO-2-03 change set"]


def test_k05_the_live_check_is_inert_once_the_entry_is_in_the_base() -> None:
    """`is_eko203_change_set` on both bases, from literal records (never the live base)."""
    pre_merge = "# record\n\n" + t3.LAST_ACCEPTED_ENTRY + "\n"
    post_merge = pre_merge + "\n" + t3.TASK_ENTRY + "\n"
    assert is_eko203_change_set(pre_merge)
    assert is_eko203_change_set(None)  # no record at the base at all
    assert not is_eko203_change_set(post_merge)
    assert not is_eko203_change_set(post_merge.replace("\n", "\r\n"))


# Demo values -------------------------------------------------------------------------------


def test_k05_no_demo_value_in_any_shipped_theme_file() -> None:
    theme = tc.repository_theme()
    assert theme
    assert t3.demo_value_findings(theme) == []


@pytest.mark.parametrize("value", t3.DEMO_VALUES)
def test_k05_a_planted_demo_value_is_named(value: str) -> None:
    theme = tc.repository_theme()
    planted = {**theme, tc.MESSAGE_FILE: theme[tc.MESSAGE_FILE] + f"\nx={value}\n".encode()}
    assert t3.demo_value_findings(planted) == [f"{tc.MESSAGE_FILE}: demo value {value!r}"]
