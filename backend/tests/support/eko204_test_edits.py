"""EKO-2-04 K-06: the only edits this change may make to EKO-2-03's test files.

Every file under `backend/tests/` whose name carries `eko203` stays byte-identical, except:

- `test_eko203_k06_evidence_images.py` (K-04's QR-guard extension) may only gain top-level
  statements after its existing ones; every existing statement, with the comments and blank lines
  before it, stays as it is.
- `test_eko203_k01_theme_content.py` (S-1, gate 1 2026-12-19) may change only the plant step of
  the two C58 tests named in `PLANT_STEP_TESTS`: their `assert` statements stay byte-identical
  and in order, and every other part of the file stays as it is. The plant step is the one
  assignment to the name in `PLANT_STEP_TESTS`; it may become several plain assignments that end
  by binding that name, whose helper names nothing after it reads. Every other statement of the
  two functions, their signatures and decorators stay as they are (R-03, review 1).

Each function works on literal texts, so fixtures exercise the rule without the live base.
"""

import ast
import fnmatch

EKO203_TEST_FILES = "backend/tests/*eko203*.py"
GUARD_FILE = "backend/tests/static/test_eko203_k06_evidence_images.py"
C58_FILE = "backend/tests/static/test_eko203_k01_theme_content.py"
# Each test whose plant step may change, with the name its plant step binds.
PLANT_STEP_TESTS = {
    "test_c58_a_listed_string_no_stylesheet_generates_fails": "text",
    "test_c58_an_unlisted_and_a_stale_hook_fail": "stale",
}


def is_eko203_test_file(path: str) -> bool:
    return fnmatch.fnmatchcase(path, EKO203_TEST_FILES)


def chunks(text: str) -> list[tuple[str | None, str]]:
    """The module as (name, text) per top-level statement, each with the comments and blank
    lines before it; a final chunk (name None) holds whatever follows the last statement."""
    lines = text.replace("\r\n", "\n").split("\n")
    found: list[tuple[str | None, str]] = []
    start = 0
    for node in ast.parse(text.replace("\r\n", "\n")).body:
        end = node.end_lineno or node.lineno
        name = node.name if isinstance(node, ast.FunctionDef | ast.ClassDef) else None
        found.append((name, "\n".join(lines[start:end])))
        start = end
    found.append((None, "\n".join(lines[start:])))
    return found


def asserts(function_text: str) -> list[str]:
    """The source of every `assert` statement of one function, in order."""
    source = function_text.strip("\n")
    tree = ast.parse(source)
    return [
        ast.get_source_segment(source, node) or ""
        for node in ast.walk(tree)
        if isinstance(node, ast.Assert)
    ]


def function_node(function_text: str) -> ast.FunctionDef:
    source = function_text.strip("\n")
    [node] = [n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)]
    return node


def binds(statement: ast.stmt) -> set[str]:
    """The plain names an assignment statement binds (tuple targets unpacked)."""
    if not isinstance(statement, ast.Assign):
        return set()
    return {
        node.id
        for target in statement.targets
        for node in ast.walk(target)
        if isinstance(node, ast.Name)
    }


def reads(statements: list[ast.stmt]) -> set[str]:
    return {
        node.id
        for statement in statements
        for node in ast.walk(statement)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }


def plant_step_only(before: str, after: str, target: str) -> bool:
    """True when `after` differs from `before` only in the plant step that binds `target`."""
    old, new = function_node(before), function_node(after)
    same = ast.dump  # structure, not formatting
    if (
        same(old.args) != same(new.args)
        or [same(d) for d in old.decorator_list] != [same(d) for d in new.decorator_list]
        or (old.returns and same(old.returns)) != (new.returns and same(new.returns))
    ):
        return False
    plants = [i for i, st in enumerate(old.body) if target in binds(st)]
    if len(plants) != 1:
        return False
    at = plants[0]
    head, tail = old.body[:at], old.body[at + 1 :]
    if len(new.body) < len(head) + len(tail) + 1:
        return False
    middle = new.body[len(head) : len(new.body) - len(tail)]
    if [same(st) for st in new.body[: len(head)]] != [same(st) for st in head]:
        return False
    if [same(st) for st in new.body[len(new.body) - len(tail) :]] != [same(st) for st in tail]:
        return False
    if not all(isinstance(st, ast.Assign) for st in middle) or binds(middle[-1]) != {target}:
        return False
    helpers = set().union(*(binds(st) for st in middle[:-1])) if middle[:-1] else set()
    parameters = {a.arg for a in old.args.args}
    return not (helpers & (reads(tail) | parameters | {target}))


def appended_only_findings(path: str, base: str, head: str) -> list[str]:
    kept, new = chunks(base)[:-1], chunks(head)
    for index, (name, text) in enumerate(kept):
        if index >= len(new) or new[index][1] != text:
            what = name or "a module-level statement"
            return [f"{path}: {what} changed; only additions after the existing code are allowed"]
    return []


def plant_step_findings(path: str, base: str, head: str) -> list[str]:
    old, new = chunks(base), chunks(head)
    if [name for name, _ in old] != [name for name, _ in new]:
        return [f"{path}: statements added, removed or reordered"]
    problems: list[str] = []
    for (name, before), (_, after) in zip(old, new, strict=True):
        if before == after:
            continue
        if name not in PLANT_STEP_TESTS:
            problems.append(f"{path}: {name or 'a module-level statement'} changed")
        elif asserts(before) != asserts(after):
            problems.append(f"{path}: an assert line of {name} changed")
        elif not plant_step_only(before, after, PLANT_STEP_TESTS[name]):
            problems.append(f"{path}: a line other than the plant step of {name} changed")
    return problems


def edit_findings(path: str, base: str | None, head: str | None) -> list[str]:
    """Findings for one EKO-2-03 test file between the base and the head."""
    if base == head:
        return []
    if base is None or head is None:
        return [f"{path}: an EKO-2-03 test file was added or removed"]
    if path == GUARD_FILE:
        return appended_only_findings(path, base, head)
    if path == C58_FILE:
        return plant_step_findings(path, base, head)
    return [f"{path}: an EKO-2-03 test file changed"]
