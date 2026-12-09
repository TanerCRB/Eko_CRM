"""EKO-1-43 K-06 (QA addition): no shell-level or action-level retry around the CI pytest runs.

The developer's guard (`test_eko143_k06_k07_guards.py`) finds a rerun *flag* added to the runtime
pytest commands. QA's mutation M-EKO-1-43-16 showed it does not find a retry written in the shell
(`run: uv run pytest ... || uv run pytest ... --lf`): the test is run a second time, only its
failures, and the job is green when the second run passes. That masks a flake exactly as
`--reruns` does, so the check below counts what a retry needs instead of naming one flag:

- a `pytest` invocation more than at the base (a second run of the suite in the same step);
- a last-failed or stepwise option (`--lf`, `--last-failed`, `--ff`, `--failed-first`, `--sw`,
  `--stepwise`);
- a line running pytest inside a shell loop or behind an `||` fallback;
- a step using a retry action (`uses: ...retry...`) or `continue-on-error`.

Like the developer's guard it judges EKO-1-43's change set only (inert once this file is in the
base); the plants and the contrast read `.github/workflows/ci.yml` as `PINNED` holds it.
"""

import re

import pytest

from tests.static.test_eko143_k06_k07_guards import (
    CI,
    CI_RUNTIME_RUN,
    base_text,
    is_eko143_change_set,
    pinned,
)
from tests.static.test_k07_changeset import in_worktree

PYTEST_RUN = re.compile(r"\bpytest\b")
RETRY_OPTIONS = re.compile(r"--lf\b|--last-failed\b|--ff\b|--failed-first\b|--sw\b|--stepwise\b")
RETRY_STEPS = re.compile(r"^\s*(-\s+)?uses:\s*\S*retry\S*|^\s*continue-on-error:", re.MULTILINE)
# A line running pytest inside a shell loop or behind an `||` fallback.
LOOPED_RUN = re.compile(r"^.*\bpytest\b.*$", re.MULTILINE)
LOOP_WORDS = re.compile(r"\b(for|while|until)\b|\|\||\bretry\b")


def looped_runs(text: str) -> int:
    return sum(1 for line in LOOPED_RUN.findall(text) if LOOP_WORDS.search(line))


def ci_retry_findings(base: str, head: str | None) -> list[str]:
    if head is None:
        return [f"{CI}: deleted"]
    found = []
    if looped_runs(head) > looped_runs(base):
        found.append(f"{CI}: a pytest run inside a loop or behind || added")
    for what, pattern in (
        ("a pytest invocation", PYTEST_RUN),
        ("a last-failed or stepwise option", RETRY_OPTIONS),
        ("a retry action or continue-on-error", RETRY_STEPS),
    ):
        if len(pattern.findall(head)) > len(pattern.findall(base)):
            found.append(f"{CI}: {what} added")
    return found


def test_k06_qa_no_retry_around_the_ci_pytest_runs() -> None:
    if not is_eko143_change_set():
        return
    assert ci_retry_findings(base_text(CI), in_worktree(CI)) == []


def runtime_step_rewritten(base: str, occurrence: int, rewrite: str) -> str:
    starts = [m.start() for m in re.finditer(re.escape(CI_RUNTIME_RUN), base)]
    assert len(starts) == 2, "the two runtime jobs' pytest commands"
    at = starts[occurrence]
    return base[:at] + rewrite + base[at + len(CI_RUNTIME_RUN) :]


RUNTIME_ARGS = CI_RUNTIME_RUN.removeprefix("run: ")
PLANTS = {
    "shell-or-rerun-last-failed": f"run: {RUNTIME_ARGS} || {RUNTIME_ARGS} --lf",
    "shell-or-rerun-whole-suite": f"run: {RUNTIME_ARGS} || {RUNTIME_ARGS}",
    "shell-loop": f"run: for i in 1 2 3; do {RUNTIME_ARGS} && break; done",
    "stepwise": f"run: {RUNTIME_ARGS} --sw",
    "continue-on-error": f"continue-on-error: true\n        run: {RUNTIME_ARGS}",
}


@pytest.mark.parametrize("occurrence", [0, 1])
@pytest.mark.parametrize("name", sorted(PLANTS))
def test_k06_qa_each_planted_ci_retry_is_found(name: str, occurrence: int) -> None:
    base = pinned(CI)
    planted = runtime_step_rewritten(base, occurrence, PLANTS[name])
    assert ci_retry_findings(base, planted) != []


def test_k06_qa_a_retry_action_step_is_found() -> None:
    base = pinned(CI)
    planted = base + "\n      - uses: nick-fields/retry@v3\n"
    assert ci_retry_findings(base, planted) != []


def test_k06_qa_contrast_unchanged_ci_and_an_unrelated_runtime_option_pass() -> None:
    base = pinned(CI)
    other = runtime_step_rewritten(base, 0, f"run: {RUNTIME_ARGS} --durations=20")
    assert ci_retry_findings(base, base) == []
    assert ci_retry_findings(base, other) == []
