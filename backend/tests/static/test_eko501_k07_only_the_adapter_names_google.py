"""EKO-5-01 K-07, static half (the draft addendum's section 1, ADR-0006-C28; Q-A1 A, Q-G1 A): the
whole of `backend/app/` is read, every file, not only the lines a change adds.

- Outside the Google adapter's package (`backend/app/integrations/google/`) and the two
  composition points `backend/app/main.py` and `backend/app/worker.py`, no module imports the
  adapter in any import form (plain, from, relative, attribute access on its parent package),
  loads a module dynamically, or holds a string that names Google, which covers the adapter's
  module path in a string as `importlib` or `__import__` would take it.
- Outside the adapter's package, no service, API, data, domain or worker module, no composition
  point, and not the provider-neutral interface module, contains a Google host, the decided scope
  string or a Google OAuth or Calendar field name, comments included.

The existing layer check reads added lines only and lets a dynamic import pass (capabilities row
20), and ruff's per-layer bans cannot tell the neutral module from the adapter, both being under
`integrations` (draft addendum C28). A planted fixture of each kind fails; the same lines inside
the adapter pass.
"""

import ast
import re
from pathlib import Path

import pytest

from tests.support.repo import REPO_ROOT

APP = "backend/app/"
ADAPTER_DIR = "backend/app/integrations/google/"
ADAPTER_MODULE = "app.integrations.google"
COMPOSITION = frozenset({"backend/app/main.py", "backend/app/worker.py"})
INTERFACE = "backend/app/integrations/calendar.py"
# Where hosts, the scope and field names may not appear: every Python module outside the adapter
# and outside `auth` and `core`. `auth` is Keycloak's OpenID Connect client, which shares OAuth's
# field names and is not an integration (ADR-0006 *Who links*); `core` reads settings only.
NEUTRAL_EXCEPT = ("backend/app/auth/", "backend/app/core/", ADAPTER_DIR)
GOOGLE = re.compile(r"google", re.IGNORECASE)
# The settings module reads the provider's name and its Google settings (ADR-0001-C10; the draft
# addendum's section 1: "read in `settings.py` from a closed set holding only `google`"): there a
# string may name Google, but never the adapter's module path.
SETTINGS = "backend/app/core/settings.py"
MODULE_PATH = re.compile(r"integrations\s*[./\\]\s*google", re.IGNORECASE)
HOSTS_AND_SCOPE = re.compile(
    r"googleapis|google\.com|googleusercontent|calendar\.events|auth/calendar", re.IGNORECASE
)
FIELD_NAMES = re.compile(
    r"\b(access_token|refresh_token|id_token|invalid_grant|invalid_token|code_verifier"
    r"|code_challenge|access_type|grant_type|error_description|extendedProperties"
    r"|privateExtendedProperty|sendUpdates|include_granted_scopes)\b"
)
DYNAMIC_LOADERS = frozenset(
    {
        "import_module",
        "__import__",
        "find_spec",
        "spec_from_file_location",
        "module_from_spec",
        "exec_module",
        "load_module",
        "run_module",
        "run_path",
    }
)


def in_adapter(path: str) -> bool:
    return path.startswith(ADAPTER_DIR)


def package_of(path: str) -> list[str]:
    """`backend/app/services/x.py` -> ["app", "services"]; a package's `__init__` is its own."""
    parts = path.removeprefix("backend/").removesuffix(".py").split("/")
    return parts[:-1]


def imported_module(path: str, node: ast.ImportFrom) -> str:
    if node.level == 0:
        return node.module or ""
    base = package_of(path)
    if node.level > 1:
        base = base[: len(base) - (node.level - 1)]
    return ".".join([*base, *([node.module] if node.module else [])])


def names_adapter(module: str) -> bool:
    return module == ADAPTER_MODULE or module.startswith(ADAPTER_MODULE + ".")


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{dotted(node.value)}.{node.attr}"
    return ""


def import_findings(path: str, source: str) -> list[str]:
    """Imports of the adapter, dynamic loads, and strings naming Google, outside the allowed."""
    if in_adapter(path) or path in COMPOSITION:
        return []
    found = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return [f"{path}: not parsed"]
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Import):
            found += [
                f"{path}:{line}: imports {a.name}" for a in node.names if names_adapter(a.name)
            ]
        elif isinstance(node, ast.ImportFrom):
            module = imported_module(path, node)
            if names_adapter(module) or (
                module == "app.integrations" and any(a.name == "google" for a in node.names)
            ):
                found.append(f"{path}:{line}: imports from {module}")
            found += [
                f"{path}:{line}: imports {a.name}" for a in node.names if a.name in DYNAMIC_LOADERS
            ]
        elif isinstance(node, ast.Attribute):
            if names_adapter(dotted(node)):
                found.append(f"{path}:{line}: names {dotted(node)}")
            if node.attr in DYNAMIC_LOADERS:
                found.append(f"{path}:{line}: loads a module by {node.attr}")
        elif isinstance(node, ast.Name) and node.id in DYNAMIC_LOADERS:
            found.append(f"{path}:{line}: loads a module by {node.id}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
            text = node.value if isinstance(node.value, str) else node.value.decode("latin-1")
            if (MODULE_PATH if path == SETTINGS else GOOGLE).search(text):
                found.append(f"{path}:{line}: a string names Google")
    return found


def content_findings(path: str, source: str) -> list[str]:
    """Hosts, the scope and Google field names in a module that must stay provider-neutral."""
    if not path.endswith(".py") or path.startswith(NEUTRAL_EXCEPT):
        return []
    found = []
    for number, line in enumerate(source.splitlines(), start=1):
        if HOSTS_AND_SCOPE.search(line):
            found.append(f"{path}:{number}: a Google host or the scope")
        match = FIELD_NAMES.search(line)
        if match:
            found.append(f"{path}:{number}: the Google field name {match.group(0)}")
    return found


def findings(files: dict[str, str]) -> list[str]:
    found = []
    for path, source in sorted(files.items()):
        if path.endswith(".py"):
            found += import_findings(path, source)
        elif not in_adapter(path) and path not in COMPOSITION and GOOGLE.search(source):
            found.append(f"{path}: names Google")
        found += content_findings(path, source)
    return found


def app_files() -> dict[str, str]:
    """Every file under `backend/app/`, compiled caches excluded."""
    root = REPO_ROOT / APP
    files = {}
    for file in sorted(root.rglob("*")):
        if not file.is_file() or "__pycache__" in file.parts:
            continue
        files[file.relative_to(REPO_ROOT).as_posix()] = file.read_text(encoding="utf-8")
    return files


def test_eko501_k07_only_the_adapter_names_google() -> None:
    files = app_files()
    assert INTERFACE in files
    assert any(in_adapter(path) for path in files)
    assert findings(files) == []


def test_eko501_k07_the_composition_points_do_build_the_adapter() -> None:
    """The check sees real imports: both composition points name the adapter, and nothing else
    does; were they exempt for nothing, this would fail."""
    files = app_files()
    for path in sorted(COMPOSITION):
        tree = ast.parse(files[path])
        modules = [
            imported_module(path, node)
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        ]
        assert any(names_adapter(m) for m in modules), path


PLANTED = {
    "static-import": "import app.integrations.google\n",
    "static-import-as": "import app.integrations.google.provider as p\n",
    "from-import": "from app.integrations.google import GoogleCalendarProvider\n",
    "from-parent": "from app.integrations import google\n",
    "relative": "from ..integrations.google import GoogleCalendarProvider\n",
    "attribute": "import app.integrations\nX = app.integrations.google\n",
    "importlib-string": (
        'import importlib\nP = importlib.import_module("app.integrations.google")\n'
    ),
    "importlib-from": 'from importlib import import_module\nP = import_module("x")\n',
    "dunder-import": 'P = __import__("app.integrations.google")\n',
    "path-in-a-string": 'P = "app/integrations/google/provider.py"\n',
    "provider-name": 'NAME = "google"\n',
    "host": "# posts to https://oauth2.googleapis.com/token\n",
    "scope": 'S = "https://www.googleapis.com/auth/calendar.events.owned"\n',
    "field-name": 'FORM = {"grant_type": "refresh_token"}\n',
}


@pytest.mark.parametrize("case", sorted(PLANTED))
@pytest.mark.parametrize(
    "where",
    ["backend/app/services/calendar_link.py", "backend/app/api/x.py", INTERFACE],
)
def test_eko501_k07_a_planted_violation_fails(case: str, where: str) -> None:
    assert findings({where: PLANTED[case]}) != [], (case, where)


@pytest.mark.parametrize("case", sorted(PLANTED))
def test_eko501_k07_contrast_the_same_lines_inside_the_adapter_pass(case: str) -> None:
    source = PLANTED[case].replace("..integrations.google", ".")
    assert findings({f"{ADAPTER_DIR}provider.py": source}) == [], case


def test_eko501_k07_contrast_the_composition_points_may_name_the_adapter() -> None:
    line = "from app.integrations.google import GoogleCalendarProvider\n"
    assert findings({path: line for path in COMPOSITION}) == []
    # A composition point names the adapter only: a host or field name there still fails.
    assert findings({"backend/app/worker.py": PLANTED["field-name"]}) != []


def test_eko501_k07_settings_may_name_google_but_not_the_adapter_path() -> None:
    assert findings({SETTINGS: 'NAME = "google"\n'}) == []
    assert findings({SETTINGS: 'P = "app.integrations.google"\n'}) != []
    assert findings({SETTINGS: 'P = "app/integrations/google/provider.py"\n'}) != []
    assert findings({SETTINGS: PLANTED["from-import"]}) != []


def test_eko501_k07_contrast_a_non_python_file_naming_google_fails() -> None:
    assert findings({"backend/app/services/ruff.toml": '"app.integrations.google".msg = "x"\n'})
    assert findings({f"{ADAPTER_DIR}ruff.toml": '"app.services".msg = "google"\n'}) == []


def test_eko501_k07_the_app_tree_is_read_from_the_disk() -> None:
    assert Path(REPO_ROOT / APP).is_dir()
    assert "backend/app/main.py" in app_files()
