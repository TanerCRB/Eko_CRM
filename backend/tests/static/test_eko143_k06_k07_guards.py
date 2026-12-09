"""EKO-1-43 K-06 and K-07: the change set loosens no assertion of the K-03 browser carrier, adds no
masking around it, and changes nothing under `backend/app/` or `backend/migrations/`.

K-06 judges `backend/tests/runtime/test_eko201_k03_shell_browser.py` at the merge base against the
working tree:

- every `assert` statement of the base occurs at the head as often as at the base (an added,
  stricter assertion is allowed; a removed or rewritten one, e.g. `logins[-1] == "/"` turned into
  `"/" in logins`, is not), and the helpers the step-5 assertions read (`login_target`,
  `started_logins`, `at_keycloak_form`, `shell_absent`) are unchanged;
- no rerun, flaky, xfail or skip name is added to the file, and no loop or `try` is added around
  the scenario's run or its browser steps;
- no `sleep` or `wait_for_timeout` call is added to `run_k03` (step 5 included);
- no rerun flag is added to `.github/workflows/ci.yml` (its runtime pytest commands) or to
  `backend/pyproject.toml` (pytest's `addopts`).

K-07: no path under `backend/app/` or `backend/migrations/` changes.

Base: $CHANGESET_BASE, else origin/main (merge base, `test_k07_changeset`). These are claims about
EKO-1-43's change set: once this file is in the base, a later change set is not this one and the
live checks have nothing to judge (inert after merge). The mutations and contrasts below never read
the live base: they plant changes into the files as `PINNED` holds them.
"""

import ast
import re
from collections import Counter
from collections.abc import Callable

import pytest

from tests.static.test_k07_changeset import at_base, changed_paths, in_worktree
from tests.support.repo import git

# origin/main when EKO-1-43 started (the merge of PR #356); copied from `git rev-parse`.
PINNED = "fdaf92aa91857f61ab481cfd12b1c5ebe5773c20"
CHECKER = "backend/tests/static/test_eko143_k06_k07_guards.py"
K03 = "backend/tests/runtime/test_eko201_k03_shell_browser.py"
CI = ".github/workflows/ci.yml"
PYPROJECT = "backend/pyproject.toml"
FORBIDDEN = ("backend/app/", "backend/migrations/")


def is_eko143_change_set() -> bool:
    return at_base(CHECKER) is None


# The helpers whose answers the step-5 assertions read: loosening one loosens the assertion.
READ_BY_ASSERTIONS = ("login_target", "started_logins", "at_keycloak_form", "shell_absent")
MASKING_NAMES = re.compile(r"\b(flaky|reruns?|rerunfailures|xfail|skip|skipif|importorskip)\b")
# A loop or `try` counts as a retry when it holds the scenario's run or one of its browser steps.
RETRIED = {"run_k03", "click", "goto", "reload", "at_keycloak_form", "wait_for_url"}
WAITS = {"sleep", "wait_for_timeout"}
RERUN_FLAGS = re.compile(
    r"--reruns?\b|--only-rerun\b|--rerun-except\b|\brerunfailures\b|--flake-finder\b"
    r"|--count\b|\bpytest[-_]retry\b|--retries\b"
)


def parsed(source: str) -> ast.Module | None:
    try:
        return ast.parse(source)
    except SyntaxError:
        return None


def top_function(tree: ast.Module, name: str) -> ast.FunctionDef | None:
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    return found[0] if len(found) == 1 else None


def names_in(node: ast.AST) -> set[str]:
    found = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            found.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            found.add(sub.attr)
    return found


def assertions(tree: ast.Module) -> Counter[str]:
    return Counter(ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Assert))


def retries(tree: ast.Module) -> int:
    loops = (ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar)
    return sum(1 for n in ast.walk(tree) if isinstance(n, loops) and names_in(n) & RETRIED)


def waits(function: ast.FunctionDef | None) -> int:
    if function is None:
        return 0
    return sum(
        1
        for n in ast.walk(function)
        if isinstance(n, ast.Call)
        and (
            (isinstance(n.func, ast.Attribute) and n.func.attr in WAITS)
            or (isinstance(n.func, ast.Name) and n.func.id in WAITS)
        )
    )


def assert_findings(base: str, head: str | None) -> list[str]:
    """Each base assertion kept as often as at the base; the helpers they read unchanged."""
    base_tree = parsed(base)
    assert base_tree is not None, "the base carrier does not parse"
    head_tree = parsed(head) if head is not None else None
    if head_tree is None:
        return [f"{K03}: deleted or not parseable"]
    kept = assertions(head_tree)
    found = [
        f"{K03}: assertion removed or changed: {text}"
        for text, count in assertions(base_tree).items()
        if kept[text] < count
    ]
    for name in READ_BY_ASSERTIONS:
        before, after = top_function(base_tree, name), top_function(head_tree, name)
        if before is None:
            raise AssertionError(f"{name} is not in the base carrier")
        if after is None or ast.unparse(after) != ast.unparse(before):
            found.append(f"{K03}: {name}, read by the assertions, changed")
    return found


def masking_findings(base: str, head: str | None) -> list[str]:
    """No rerun, flaky, xfail or skip name; no retry around the run; no wait added to the run."""
    base_tree, head_tree = parsed(base), parsed(head) if head is not None else None
    assert base_tree is not None, "the base carrier does not parse"
    if head is None or head_tree is None:
        return [f"{K03}: deleted or not parseable"]
    found = []
    if len(MASKING_NAMES.findall(head)) > len(MASKING_NAMES.findall(base)):
        found.append(f"{K03}: a rerun, flaky, xfail or skip name added")
    if retries(head_tree) > retries(base_tree):
        found.append(f"{K03}: a loop or try added around the run or its browser steps")
    if waits(top_function(head_tree, "run_k03")) > waits(top_function(base_tree, "run_k03")):
        found.append(f"{K03}: a sleep or wait_for_timeout added to run_k03")
    return found


def rerun_flag_findings(path: str, base: str, head: str | None) -> list[str]:
    if head is None:
        return [f"{path}: deleted"]
    if len(RERUN_FLAGS.findall(head)) > len(RERUN_FLAGS.findall(base)):
        return [f"{path}: a rerun flag added"]
    return []


def path_findings(changed: list[str]) -> list[str]:
    return [f"{path}: under {FORBIDDEN}" for path in changed if path.startswith(FORBIDDEN)]


def k03_findings(base: str, head: str | None) -> list[str]:
    return assert_findings(base, head) + masking_findings(base, head)


# The live claims on this change set -----------------------------------------------------------


def base_text(path: str) -> str:
    text = at_base(path)
    assert text is not None, f"{path} is not in the base"
    return text


def test_k06_k03_assertions_kept_and_nothing_masks_the_carrier() -> None:
    if not is_eko143_change_set():
        return
    assert k03_findings(base_text(K03), in_worktree(K03)) == []


def test_k06_no_rerun_flag_in_ci_or_pytest_options() -> None:
    if not is_eko143_change_set():
        return
    found = []
    for path in (CI, PYPROJECT):
        found += rerun_flag_findings(path, base_text(path), in_worktree(path))
    assert found == []


def test_k07_nothing_under_backend_app_or_migrations_changes() -> None:
    if not is_eko143_change_set():
        return
    assert path_findings(changed_paths()) == []


# Mutations and contrasts, planted into the pinned files ---------------------------------------


def pinned(path: str) -> str:
    return git("show", f"{PINNED}:{path}")


def replaced_once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times, not once"
    return text.replace(old, new)


STEP5_ASSERT = 'assert logins[-1] == "/", f"after logout: login starts {logins}"'
STEP5_CLICK = (
    '            page.get_by_role("region", name=ACCOUNT)'
    '.get_by_role("button", name=LOGOUT).click()\n'
)
TEST_DEF = "def test_k03_anonymous_deep_links_login_without_google_reload_and_logout("
RUN_CALL = "    run_k03(keycloak_running, chromium_executable)\n"
CI_RUNTIME_RUN = 'run: uv run pytest -m "runtime or previous_release" tests/runtime -v'

Plant = Callable[[str], str]

K03_MUTATIONS: dict[str, Plant] = {
    "last-start-to-membership": lambda t: replaced_once(
        t, STEP5_ASSERT, 'assert "/" in logins, f"after logout: login starts {logins}"'
    ),
    "old-cookie-assert-removed": lambda t: replaced_once(
        t, "            assert app.session_view(composition, old_session).status_code == 401\n", ""
    ),
    "form-count-loosened": lambda t: replaced_once(
        t,
        'return page.locator("#kc-form-login").count() == 1',
        'return page.locator("#kc-form-login").count() >= 0',
    ),
    "flaky-marker": lambda t: replaced_once(
        t, TEST_DEF, "@pytest.mark.flaky(reruns=2)\n" + TEST_DEF
    ),
    "xfail-marker": lambda t: replaced_once(
        t,
        "pytestmark = pytest.mark.runtime\n",
        "pytestmark = [pytest.mark.runtime, pytest.mark.xfail(strict=False)]\n",
    ),
    "skip-call": lambda t: replaced_once(t, RUN_CALL, '    pytest.skip("flaky")\n' + RUN_CALL),
    "retry-loop-around-run": lambda t: replaced_once(
        t,
        RUN_CALL,
        "    for attempt in range(3):\n"
        "        try:\n"
        "            run_k03(keycloak_running, chromium_executable)\n"
        "            break\n"
        "        except AssertionError:\n"
        "            if attempt == 2:\n"
        "                raise\n",
    ),
    "step5-wait-for-timeout": lambda t: replaced_once(
        t, STEP5_CLICK, STEP5_CLICK + "            page.wait_for_timeout(3000)\n"
    ),
    "step5-time-sleep": lambda t: replaced_once(
        t,
        STEP5_CLICK,
        STEP5_CLICK + "            import time\n\n            time.sleep(3)\n",
    ),
}


@pytest.mark.parametrize("name", sorted(K03_MUTATIONS))
def test_k06_each_named_change_to_the_carrier_is_found(name: str) -> None:
    base = pinned(K03)
    assert k03_findings(base, K03_MUTATIONS[name](base)) != []


def test_k06_a_deleted_carrier_is_found() -> None:
    assert k03_findings(pinned(K03), None) != []


def test_k06_contrast_the_pinned_carrier_and_a_stricter_added_assertion_pass() -> None:
    base = pinned(K03)
    stricter = replaced_once(
        base,
        "            " + STEP5_ASSERT + "\n",
        "            "
        + STEP5_ASSERT
        + "\n"
        + '            assert all(start == "/" for start in logins[2:]), logins\n',
    )
    assert k03_findings(base, base) == []
    assert k03_findings(base, stricter) == []


@pytest.mark.parametrize("occurrence", [0, 1])
def test_k06_a_rerun_flag_on_either_runtime_pytest_command_is_found(occurrence: int) -> None:
    base = pinned(CI)
    starts = [m.start() for m in re.finditer(re.escape(CI_RUNTIME_RUN), base)]
    assert len(starts) == 2, "the two runtime jobs' pytest commands"
    at = starts[occurrence] + len(CI_RUNTIME_RUN)
    planted = base[:at] + " --reruns 2" + base[at:]
    assert rerun_flag_findings(CI, base, planted) != []


def test_k06_a_rerun_option_in_pytest_addopts_is_found() -> None:
    base = pinned(PYPROJECT)
    planted = replaced_once(base, "--strict-markers", "--strict-markers --reruns 2")
    assert rerun_flag_findings(PYPROJECT, base, planted) != []


def test_k06_contrast_unchanged_ci_and_pytest_options_pass() -> None:
    for path in (CI, PYPROJECT):
        base = pinned(path)
        assert rerun_flag_findings(path, base, base) == []


@pytest.mark.parametrize(
    "path",
    [
        "backend/app/api/auth.py",
        "backend/app/auth/sessions.py",
        "backend/migrations/versions/0099_planted.py",
    ],
)
def test_k07_a_change_under_backend_app_or_migrations_is_found(path: str) -> None:
    assert path_findings(["docs/evidence/EKO-1-43/README.md", path]) != []


def test_k07_contrast_the_task_paths_pass() -> None:
    allowed = [
        "backend/tests/runtime/test_eko143_k02_logout_held_401.py",
        "backend/tests/runtime/eko143_trace.py",
        CHECKER,
        "docs/evidence/EKO-1-43/README.md",
        "frontend/src/api/navigation.ts",
        "frontend/tests/api/logout-latch.test.ts",
        "backend/application.txt",
    ]
    assert path_findings(allowed) == []
