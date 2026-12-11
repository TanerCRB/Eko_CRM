"""EKO-1-44 K-05: nothing that controls the whole frontend suite masks a slow test.

A permanent guard on the current tree (not a change-set check). It reads as data the `test` block of
`frontend/vite.config.ts`, `frontend/tests/setup.ts`, `scripts.test` in `frontend/package.json` and
the frontend "Unit tests" step of `.github/workflows/ci.yml`, and is red when:

- the `test` block holds `testTimeout`, `hookTimeout`, `retry`, `bail`, `passWithNoTests`,
  `sequence`, or a parallelism key (`maxWorkers`, `minWorkers`, `fileParallelism`, `pool`,
  `poolOptions`) not named in `ALLOWED_PARALLELISM_KEYS`;
- the block would let the guard be switched off from the config it guards: `include` or `setupFiles`
  changed from the pinned values, `exclude`, `projects`, `workspace`, `mergeConfig`, a spread or a
  computed key in the block, a second `vitest.config.*` / `vitest.workspace.*` file, or no `test`
  block at all;
- setup.ts mentions `setConfig` (the way `vi.setConfig({ testTimeout })` raises a timeout);
- `scripts.test` is anything other than `vitest run`, or a `pretest`/`posttest` script exists;
- the CI step "Unit tests" is not exactly `pnpm test` in `frontend`, carries `continue-on-error`, an
  `if`/`env`/`uses`/`with` key, or sits in a job with `continue-on-error` or a retry action, or the
  workflow runs `vitest` / `pnpm test` more than once, or names a `VITEST` variable.

A per-test timeout (`it(..., { timeout })`) is K-04's and is not looked at here.

If the fix legitimately needs a parallelism key (gate-1 G-A2 A: only when K-01 names worker
over-subscription), name it in `ALLOWED_PARALLELISM_KEYS` below, a one-line change.

Stated limits (text, not meaning): TypeScript is not parsed. A key written through a spread, a
computed key or a merged config is caught by those shapes, not by value; a setting that reaches
Vitest by a route not listed (an env variable set in the shell of a runner, a `vitest.config` in
another directory, a `--config` flag outside `scripts.test`) is not
seen; `include`/`setupFiles` are read as
string-literal arrays only; comments are ignored, so a forbidden word only in a comment is not a
finding; the CI step is found by its name "Unit tests".
"""

import json
import re
from collections.abc import Collection
from typing import Any

import pytest
import yaml

from tests.support.repo import REPO_ROOT, read_text, tracked_files

VITE_CONFIG = "frontend/vite.config.ts"
SETUP = "frontend/tests/setup.ts"
PACKAGE = "frontend/package.json"
CI = ".github/workflows/ci.yml"

# One-line change when the frontend fix legitimately needs one (G-A2 A); empty means none allowed.
ALLOWED_PARALLELISM_KEYS: frozenset[str] = frozenset()

PINNED_INCLUDE = ["tests/**/*.test.{ts,tsx}"]
PINNED_SETUP_FILES = ["tests/setup.ts"]
MASKING_KEYS = ("testTimeout", "hookTimeout", "retry", "bail", "passWithNoTests", "sequence")
PARALLELISM_KEYS = ("maxWorkers", "minWorkers", "fileParallelism", "pool", "poolOptions")
SWITCH_OFF_KEYS = ("exclude", "projects", "workspace", "mergeConfig")
OTHER_CONFIG = re.compile(r"^frontend/vitest\.(config|workspace)\.[^/]+$")
UNIT_STEP = "Unit tests"


def strip_comments(text: str) -> str:
    """Drop `//` and `/* */` comments; string and template literals are kept whole."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            out.append(" ")
        else:
            out.append(c)
            i += 1
    return "".join(out)


def extract_test_block(code: str) -> str | None:
    """The text between the braces of `test: { ... }`, strings respected; None when absent."""
    found = re.search(r"\btest[\"']?\s*:\s*\{", code)
    if found is None:
        return None
    start = found.end()
    depth, i, n = 1, start, len(code)
    while i < n:
        c = code[i]
        if c in "\"'`":
            j = i + 1
            while j < n and code[j] != c:
                j += 2 if code[j] == "\\" else 1
            i = j
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return code[start:i]
        i += 1
    return None


def string_array(block: str, key: str) -> list[str] | None:
    found = re.search(rf"[\"']?\b{key}[\"']?\s*:\s*\[([^\]]*)\]", block)
    if found is None:
        return None
    return re.findall(r"[\"']([^\"']*)[\"']", found.group(1))


def vite_findings(text: str | None, allowed: Collection[str]) -> list[str]:
    if text is None:
        return [f"{VITE_CONFIG}: missing"]
    block = extract_test_block(strip_comments(text))
    if block is None:
        return [f"{VITE_CONFIG}: no `test` block"]
    found = []
    for key in (
        *MASKING_KEYS,
        *(k for k in PARALLELISM_KEYS if k not in allowed),
        *SWITCH_OFF_KEYS,
    ):
        if re.search(rf"\b{key}\b", block):
            found.append(f"{VITE_CONFIG}: `{key}` in the test block")
    if "..." in block:
        found.append(f"{VITE_CONFIG}: a spread in the test block hides keys")
    if re.search(r"(^|[,{])\s*\[", block):
        found.append(f"{VITE_CONFIG}: a computed key in the test block hides keys")
    for key, pinned in (("include", PINNED_INCLUDE), ("setupFiles", PINNED_SETUP_FILES)):
        if string_array(block, key) != pinned:
            found.append(f"{VITE_CONFIG}: `{key}` is not {pinned}")
    return found


def setup_findings(text: str | None) -> list[str]:
    if text is None:
        return [f"{SETUP}: missing"]
    if re.search(r"\bsetConfig\b", strip_comments(text)):
        return [f"{SETUP}: setConfig changes the suite's settings"]
    return []


def package_findings(text: str | None) -> list[str]:
    if text is None:
        return [f"{PACKAGE}: missing"]
    scripts: dict[str, Any] = json.loads(text).get("scripts", {})
    found = []
    if scripts.get("test") != "vitest run":
        found.append(f"{PACKAGE}: scripts.test is {scripts.get('test')!r}, not 'vitest run'")
    for hook in ("pretest", "posttest"):
        if hook in scripts:
            found.append(f"{PACKAGE}: a `{hook}` script runs around the tests")
    return found


def ci_findings(text: str | None) -> list[str]:
    if text is None:
        return [f"{CI}: missing"]
    workflow = yaml.safe_load(text)
    jobs: dict[str, Any] = workflow.get("jobs") or {}
    steps = [
        (name, job, step)
        for name, job in jobs.items()
        for step in job.get("steps") or []
        if step.get("name") == UNIT_STEP
    ]
    if len(steps) != 1:
        return [f"{CI}: expected exactly one step named {UNIT_STEP!r}, found {len(steps)}"]
    found = []
    _, job, step = steps[0]
    if step.get("run", "").strip() != "pnpm test" or step.get("working-directory") != "frontend":
        found.append(f"{CI}: the {UNIT_STEP!r} step is not `pnpm test` in frontend")
    if set(step) - {"name", "working-directory", "run"}:
        found.append(f"{CI}: the {UNIT_STEP!r} step carries a key beyond name, directory and run")
    if "continue-on-error" in job:
        found.append(f"{CI}: continue-on-error on the job of the {UNIT_STEP!r} step")
    for other in job.get("steps") or []:
        if re.search(r"retry", str(other.get("uses", "")), re.IGNORECASE):
            found.append(f"{CI}: a retry action in the job of the {UNIT_STEP!r} step")
    runs = [str(s.get("run", "")) for j in jobs.values() for s in j.get("steps") or []]
    runners = sum(len(re.findall(r"\bpnpm\s+(?:run\s+)?test\b|\bvitest\b", r)) for r in runs)
    if runners != 1:
        found.append(f"{CI}: {runners} runs of the frontend tests, expected exactly 1")
    if "VITEST" in text:
        found.append(f"{CI}: a VITEST variable is named")
    return found


def other_config_findings(files: list[str]) -> list[str]:
    return [
        f"{p}: a second Vitest config would override or hide the guarded one"
        for p in files
        if OTHER_CONFIG.match(p)
    ]


def all_findings(
    vite: str | None,
    setup: str | None,
    package: str | None,
    ci: str | None,
    files: list[str],
    allowed: Collection[str] = ALLOWED_PARALLELISM_KEYS,
) -> list[str]:
    return [
        *vite_findings(vite, allowed),
        *setup_findings(setup),
        *package_findings(package),
        *ci_findings(ci),
        *other_config_findings(files),
    ]


def live() -> dict[str, Any]:
    return {
        "vite": read_text(VITE_CONFIG),
        "setup": read_text(SETUP),
        "package": read_text(PACKAGE),
        "ci": read_text(CI),
        "files": tracked_files(),
    }


def planted(**edits: str) -> dict[str, Any]:
    state = live()
    for name, replacement in edits.items():
        state[name] = replacement
    return state


def edited(text: str | None, old: str, new: str) -> str:
    assert text is not None and old in text, f"the plant's anchor {old!r} is gone"
    return text.replace(old, new, 1)


def test_k05_the_current_suite_settings_have_none_of_the_masking_shapes() -> None:
    assert all_findings(**live()) == []


# Each plant is (state key, anchor in the live text, replacement, a word the finding must carry).
PLANTS: dict[str, tuple[str, str, str, str]] = {
    "test-timeout": ("vite", "css: true,", "css: true,\n    testTimeout: 15000,", "testTimeout"),
    "retry": ("vite", "css: true,", "css: true,\n    retry: 2,", "retry"),
    "hook-timeout": ("vite", "css: true,", "css: true,\n    hookTimeout: 30000,", "hookTimeout"),
    "bail": ("vite", "css: true,", "css: true,\n    bail: 1,", "bail"),
    "pass-with-no-tests": (
        "vite",
        "css: true,",
        "css: true,\n    passWithNoTests: true,",
        "passWithNoTests",
    ),
    "sequence": ("vite", "css: true,", "css: true,\n    sequence: { shuffle: true },", "sequence"),
    "quoted-key": ("vite", "css: true,", 'css: true,\n    "testTimeout": 15000,', "testTimeout"),
    "max-workers": ("vite", "css: true,", "css: true,\n    maxWorkers: 2,", "maxWorkers"),
    "min-workers": ("vite", "css: true,", "css: true,\n    minWorkers: 1,", "minWorkers"),
    "file-parallelism": (
        "vite",
        "css: true,",
        "css: true,\n    fileParallelism: false,",
        "fileParallelism",
    ),
    "pool": ("vite", "css: true,", 'css: true,\n    pool: "forks",', "pool"),
    "pool-options": ("vite", "css: true,", "css: true,\n    poolOptions: {},", "poolOptions"),
    "spread": ("vite", "css: true,", "css: true,\n    ...extra,", "spread"),
    "computed-key": ("vite", "css: true,", "css: true,\n    [name]: 15000,", "computed"),
    "setup-files-repointed": ("vite", '"tests/setup.ts"', '"tests/other-setup.ts"', "setupFiles"),
    "setup-files-dropped": ("vite", '    setupFiles: ["tests/setup.ts"],\n', "", "setupFiles"),
    "include-narrowed": (
        "vite",
        '"tests/**/*.test.{ts,tsx}"',
        '"tests/features/**/*.test.tsx"',
        "include",
    ),
    "exclude-added": (
        "vite",
        "css: true,",
        'css: true,\n    exclude: ["tests/features/customers/**"],',
        "exclude",
    ),
    "projects-added": ("vite", "css: true,", "css: true,\n    projects: [],", "projects"),
    "test-block-removed": ("vite", "test: {", "other: {", "test"),
    "set-config": (
        "setup",
        'import { afterEach } from "vitest";',
        'import { afterEach, vi } from "vitest";\nvi.setConfig({ testTimeout: 15000 });',
        "setConfig",
    ),
    "set-config-aliased": (
        "setup",
        'import { afterEach } from "vitest";',
        'import { afterEach, vi } from "vitest";\nconst { setConfig } = vi;',
        "setConfig",
    ),
    "script-retry": (
        "package",
        '"test": "vitest run"',
        '"test": "vitest run --retry=2"',
        "scripts.test",
    ),
    "script-other-config": (
        "package",
        '"test": "vitest run"',
        '"test": "vitest run --config other.ts"',
        "scripts.test",
    ),
    "script-pretest": (
        "package",
        '"test": "vitest run"',
        '"pretest": "echo",\n    "test": "vitest run"',
        "pretest",
    ),
    "ci-or-fallback": ("ci", "run: pnpm test\n", "run: pnpm test || pnpm test\n", "pnpm test"),
    "ci-loop": (
        "ci",
        "run: pnpm test\n",
        "run: for i in 1 2 3; do pnpm test && break; done\n",
        "pnpm test",
    ),
    "ci-continue-on-error-step": (
        "ci",
        "        run: pnpm test\n",
        "        continue-on-error: true\n        run: pnpm test\n",
        "carries a key",
    ),
    "ci-env": (
        "ci",
        "        run: pnpm test\n",
        "        env:\n          CI_X: 1\n        run: pnpm test\n",
        "carries a key",
    ),
    "ci-second-run": (
        "ci",
        "      - name: Type check and build\n",
        "      - name: Again\n        working-directory: frontend\n        run: pnpm test\n"
        "      - name: Type check and build\n",
        "runs of the frontend tests",
    ),
    "ci-vitest-variable": (
        "ci",
        "      - name: Unit tests\n",
        "      - name: Unit tests\n        # VITEST_MAX_WORKERS=1\n",
        "VITEST",
    ),
    "ci-flag": ("ci", "run: pnpm test\n", "run: pnpm test --retry=2\n", "pnpm test"),
}


@pytest.mark.parametrize("name", sorted(PLANTS))
def test_k05_each_planted_setting_turns_the_guard_red(name: str) -> None:
    key, anchor, replacement, word = PLANTS[name]
    state = live()
    state[key] = edited(state[key], anchor, replacement)
    findings = all_findings(**state)
    assert findings != [], name
    assert any(word in f for f in findings), (name, findings)


def test_k05_a_job_level_continue_on_error_or_retry_action_is_found() -> None:
    ci = live()["ci"]
    job = edited(ci, "  frontend:\n", "  frontend:\n    continue-on-error: true\n")
    action = edited(
        ci,
        "      - name: Unit tests\n",
        "      - uses: nick-fields/retry@v3\n      - name: Unit tests\n",
    )
    assert any("job" in f for f in all_findings(**planted(ci=job)))
    assert any("retry action" in f for f in all_findings(**planted(ci=action)))


@pytest.mark.parametrize("path", ["frontend/vitest.config.ts", "frontend/vitest.workspace.ts"])
def test_k05_a_second_vitest_config_is_found(path: str) -> None:
    state = live()
    state["files"] = [*state["files"], path]
    assert any(path in f for f in all_findings(**state))


@pytest.mark.parametrize("name", ["vite", "setup", "package", "ci"])
def test_k05_a_missing_file_is_found(name: str) -> None:
    assert all_findings(**planted(**{name: None})) != []  # type: ignore[arg-type]  # None is the missing-file case


def test_k05_the_allowance_names_one_key_and_nothing_else() -> None:
    state = planted(vite=edited(live()["vite"], "css: true,", "css: true,\n    maxWorkers: 2,"))
    assert all_findings(**state, allowed={"maxWorkers"}) == []
    assert any(
        "minWorkers" in f
        for f in all_findings(
            **planted(vite=edited(live()["vite"], "css: true,", "css: true,\n    minWorkers: 2,")),
            allowed={"maxWorkers"},
        )
    )
    both = edited(state["vite"], "css: true,", "css: true,\n    testTimeout: 15000,")
    assert any(
        "testTimeout" in f for f in all_findings(**planted(vite=both), allowed={"maxWorkers"})
    )


def test_k05_comments_and_the_glob_in_a_string_are_read_correctly() -> None:
    vite = live()["vite"]
    assert (
        vite_findings(
            edited(vite, "css: true,", "css: true, // retry is not set here"), frozenset()
        )
        == []
    )
    assert (
        vite_findings(edited(vite, "css: true,", "css: true, /* testTimeout */"), frozenset()) == []
    )
    assert setup_findings("// vi.setConfig is not used\nimport 'x';") == []


def test_k05_the_guard_reads_the_real_repository_files() -> None:
    assert (REPO_ROOT / VITE_CONFIG).is_file() and (REPO_ROOT / CI).is_file()
