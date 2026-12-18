"""K-07: the change set and the tracked files. Base: $CHANGESET_BASE, else origin/main."""

import os
import struct
import subprocess
import zlib
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.support import repo_checks as rc
from tests.support.repo import REPO_ROOT, git

ADR_DIR = "docs/architecture/decisions"
REGISTER = "docs/architecture/architecture-sensitive-paths.md"
UNCHANGED_ADRS = ("ADR-0001-application-stack.md", "ADR-0006-google-calendar.md")
CASES: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent / "fixtures" / "changeset_cases.yaml").read_text(encoding="utf-8")
)
# Present only once this change set is in the base: its rows are then no longer "the change".
EKO_1_06_MARKER = "### 2026-10-28 — ADR-0002-C12 restated"


def merge_base() -> str:
    base = os.environ.get("CHANGESET_BASE") or "origin/main"
    return git("merge-base", base, "HEAD").strip()


# Q-A6 A (EKO-2-03, gate 1 2026-12-17), a declared guard change: an added PNG or JPEG image is
# read by its bytes, not skipped. Only these magic bytes admit a file that is not UTF-8.
IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


def decode_stored(data: bytes) -> str:
    """A stored file as text for the line scans. UTF-8 first; a file that is not UTF-8 is
    accepted only when its magic bytes say PNG or JPEG, and is then read as Latin-1 (one
    character per byte, nothing dropped), so the same patterns scan its bytes. Any other
    undecodable file still raises."""
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        if data.startswith(IMAGE_MAGIC):
            return data.decode("latin-1")
        raise


def at_base(path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{merge_base()}:{path}"],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    if result.returncode != 0:
        return None
    text = decode_stored(result.stdout)
    if result.stdout.startswith(IMAGE_MAGIC):
        return text
    # As the former text-mode read did (universal newlines).
    return text.replace("\r\n", "\n").replace("\r", "\n")


def in_worktree(path: str) -> str | None:
    """The file as Git would store it: CRLF from a Windows checkout normalised (`text=auto`);
    an image (see `decode_stored`) is binary to Git and keeps its bytes."""
    file = REPO_ROOT / path
    if not file.is_file():
        return None
    data = file.read_bytes()
    text = decode_stored(data)
    return text if data.startswith(IMAGE_MAGIC) else text.replace("\r\n", "\n")


def changed_paths() -> list[str]:
    """Both sides of every rename, mode changes included, plus files Git would add."""
    out = git("diff", "--name-status", "-M", merge_base(), "--")
    paths = [p for line in out.splitlines() for p in line.split("\t")[1:]]
    return sorted(set(paths) | set(git("ls-files", "--others", "--exclude-standard").split()))


def is_eko_1_06_change_set() -> bool:
    adr_0002 = at_base(f"{ADR_DIR}/ADR-0002-database-and-migrations.md") or ""
    return EKO_1_06_MARKER not in adr_0002


# Accepted ADR text --------------------------------------------------------------------------


def adr_files_at_base() -> list[str]:
    listed = git("ls-tree", "--name-only", merge_base(), f"{ADR_DIR}/").split()
    return [p for p in listed if p.rsplit("/", 1)[-1].startswith("ADR-")]


def test_k07_adr_files_change_only_by_appended_dated_addenda() -> None:
    """Live invariant: accepted ADR text changes only by appended dated addenda, on every branch."""
    problems = []
    for path in adr_files_at_base():
        base, head = at_base(path), in_worktree(path)
        if head is None:
            problems.append(f"{path}: deleted")
        elif base is not None:
            problems += [f"{path}: {p}" for p in rc.adr_append_only(base, head)]
    assert problems == []


def test_k07_adr_0001_and_0006_are_unchanged() -> None:
    if not is_eko_1_06_change_set():
        return
    for name in UNCHANGED_ADRS:
        assert at_base(f"{ADR_DIR}/{name}") == in_worktree(f"{ADR_DIR}/{name}"), name


ADDENDUM = "\n### 2026-10-29 — A later addendum\n\nText.\n"


def test_k07_adr_check_passes_an_appended_dated_addendum() -> None:
    base = "# ADR\n\n## Addenda\n\n### 2026-10-27 — First\n\nAccepted text.\n"
    assert rc.adr_append_only(base, base + ADDENDUM) == []


@pytest.mark.parametrize(
    "edit",
    [
        lambda b: b.replace("Accepted text.", "Accepted words.") + ADDENDUM,
        lambda b: b.replace("Accepted text.\n", "Accepted text. \n"),
        lambda b: b.replace("\n", "\r\n"),
        lambda b: b.replace("### 2026-10-27", ADDENDUM.strip() + "\n\n### 2026-10-27"),
        lambda b: b + "\n## New section\n",
        lambda b: b + "\n### Undated addendum\n",
    ],
    ids=["word", "whitespace", "line-endings", "inserted-between", "new-section", "undated"],
)
def test_k07_adr_check_fails_on_an_edit_of_accepted_text(edit: Any) -> None:
    base = "# ADR\n\n## Addenda\n\n### 2026-10-27 — First\n\nAccepted text.\n"
    assert rc.adr_append_only(base, edit(base)) != []


# docs/prototype/ ----------------------------------------------------------------------------


def test_k07_nothing_under_docs_prototype_changes() -> None:
    """Live invariant: docs/prototype/ is a sensitive-data boundary, untouched on every branch."""
    assert [p for p in changed_paths() if p.startswith("docs/prototype/")] == []


# The sensitive-paths register ---------------------------------------------------------------


def test_k07_register_changes_only_by_the_two_approved_edits() -> None:
    base, head = at_base(REGISTER), in_worktree(REGISTER)
    assert base is not None and head is not None
    if base == head or not is_eko_1_06_change_set():
        return
    assert rc.register_edits(base, head) == []


def register_variants() -> dict[str, Any]:
    return {
        "compose-row-without-auth": lambda t: t.replace(
            "dependencies, schema, auth, secrets", "dependencies, schema, secrets"
        ),
        "caddyfile-row-dropped": lambda t: "\n".join(
            line for line in t.split("\n") if not line.startswith("| `**/Caddyfile*`")
        ),
        "gitignore-row-dropped": lambda t: "\n".join(
            line for line in t.split("\n") if not line.startswith("| `**/.gitignore`")
        ),
        "class-table-edited": lambda t: t.replace("| yes | no — it is fixed |", "| no | no |"),
        "paragraph-edited": lambda t: t.replace("when in doubt, add it", "when in doubt, skip"),
    }


@pytest.mark.parametrize("variant", sorted(register_variants()))
def test_k07_register_check_fails_on_any_other_edit(variant: str) -> None:
    base, head = at_base(REGISTER), in_worktree(REGISTER)
    assert base is not None and head is not None
    if not is_eko_1_06_change_set():
        return
    changed = register_variants()[variant](head)
    assert changed != head, variant
    assert rc.register_edits(base, changed) != []


# ADR-0004-C9 on tracked files ----------------------------------------------------------------


def test_k07_c9_no_tracked_file_assigns_a_secret(
    repo_files: dict[str, str], secret_inventory: set[str]
) -> None:
    assert rc.secret_assignments(repo_files, secret_inventory) == []


@pytest.mark.parametrize("item", CASES["secret_assignments"], ids=lambda c: c["path"])
def test_k07_c9_fails_on_an_assigned_secret(
    item: dict[str, str], secret_inventory: set[str]
) -> None:
    assert rc.secret_assignments({item["path"]: item["text"]}, secret_inventory) != []


@pytest.mark.parametrize("item", CASES["allowed_references"], ids=lambda c: c["path"])
def test_k07_c9_allows_only_the_required_reference(
    item: dict[str, str], secret_inventory: set[str]
) -> None:
    assert rc.secret_assignments({item["path"]: item["text"]}, secret_inventory) == []


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.example",
        ".env.local",
        "backend/.env",
        "proxy/.env.production",
        # S-01: names without a dot after `.env` are `.env*` files too.
        ".env-dev",
        ".env_pilot",
        ".envrc",
        "backend/.env-prod",
    ],
)
def test_k07_c9_gitignore_excludes_every_env_file(path: str) -> None:
    ignored = subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=REPO_ROOT)
    assert ignored.returncode == 0, path


def test_k07_c9_every_build_context_has_a_dockerignore_excluding_env(
    repo_files: dict[str, str], rendered_dev: dict[str, Any]
) -> None:
    contexts = []
    for service in rendered_dev["services"].values():
        if "build" in service:
            context = os.path.relpath(service["build"]["context"], REPO_ROOT).replace("\\", "/")
            contexts.append("" if context == "." else context)
    assert rc.dockerignore_violations(repo_files, contexts) == []


def test_k07_c9_dockerignore_check_fails_without_the_env_lines() -> None:
    files = {"backend/.dockerignore": ".venv\n.env\n"}
    assert rc.dockerignore_violations(files, ["backend"]) != []
    assert rc.dockerignore_violations({}, ["proxy"]) != []


# Personal data and staff accounts -----------------------------------------------------------


def added_lines() -> dict[str, list[str]]:
    lines: dict[str, list[str]] = {}
    for path in changed_paths():
        text = in_worktree(path)
        if text is None or path in rc.CHECK_FIXTURES:
            continue
        base = at_base(path)
        old = set((base or "").split("\n"))
        lines[path] = [line for line in text.split("\n") if line not in old]
    return lines


def test_k07_no_real_person_data_in_added_lines() -> None:
    """Live invariant: no branch adds a real person's data (ADR-0005: tests hold synthetic data)."""
    assert rc.personal_data(added_lines()) == []


def test_k07_criterion_value_allowance_is_exact_and_bound_to_its_file() -> None:
    """H6-D A (Issue #195): one exact value, in the one file whose criterion names it."""
    path = "backend/tests/runtime/eko301/test_eko301_k03_phone_and_email.py"
    lines = CASES["criterion_value_contrasts"]
    assert list(rc.criterion_values()) == [path]
    assert rc.personal_data({path: [lines["allowed"]]}) == []
    assert rc.personal_data({path: [lines["other_value"]]}) != []
    assert rc.personal_data({path: [lines["other_on_the_line"]]}) != []
    assert rc.personal_data({"backend/tests/runtime/other.py": [lines["allowed"]]}) != []


@pytest.mark.parametrize("line", CASES["personal_data"])
def test_k07_personal_data_check_fails_on_a_real_looking_value(line: str) -> None:
    assert rc.personal_data({"x.txt": [line]}) != []


def test_k07_personal_data_check_passes_reserved_domains() -> None:
    lines = ["rep@example.com", "a@eko.test", "b@x.invalid", "c@auth.localhost"]
    assert rc.personal_data({"x.txt": lines}) == []


def test_k07_no_identity_file_holds_users(repo_files: dict[str, str]) -> None:
    assert rc.identity_users(repo_files) == []
    assert rc.identity_users({"identity/realm.json": '{"realm": "eko", "users": []}'}) != []


# Q-A6 A contrasts: the image reader scans bytes and admits nothing else ---------------------


def png_with_text_chunk(text: bytes) -> bytes:
    """A minimal PNG whose tEXt chunk holds `text`, with one byte that is not UTF-8."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    pixels = zlib.compress(b"\x00\xff")
    return (
        IMAGE_MAGIC[0]
        + chunk(b"IHDR", header)
        + chunk(b"tEXt", b"Comment\x00" + text + b" \xff\xfe")
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


# Built, never written: a contiguous NIP-shaped value on this line would trip the guard itself.
PLANTED_NIP = ("12345" + "67890").encode("ascii")


def test_k07_qa6_a_nip_planted_in_a_png_text_chunk_is_found() -> None:
    image = png_with_text_chunk(PLANTED_NIP)
    try:
        image.decode("utf-8")
        raise AssertionError("fixture premise: the PNG must not be UTF-8")
    except UnicodeDecodeError:
        pass
    text = decode_stored(image)
    assert rc.personal_data({"x.png": text.split("\n")}) == ["x.png: NIP-shaped value"]
    clean = decode_stored(png_with_text_chunk(b"synthetic"))
    assert rc.personal_data({"x.png": clean.split("\n")}) == []


def test_k07_qa6_a_jpeg_bytes_are_scanned_too() -> None:
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00 " + PLANTED_NIP + b" \xff\xd9"
    assert rc.personal_data({"x.jpg": decode_stored(jpeg).split("\n")}) == [
        "x.jpg: NIP-shaped value"
    ]


@pytest.mark.parametrize(
    "data",
    [
        b"\xff\xfe\x00binary",
        b"GIF89a\xff\xfe",
        b"\x89PNG\r\n\x1a\xff",  # a PNG signature cut short
        b"%PDF-1.7 \xff\xfe",
    ],
    ids=["no-magic", "gif", "truncated-png-magic", "pdf"],
)
def test_k07_qa6_a_any_other_undecodable_file_still_fails(data: bytes) -> None:
    with pytest.raises(UnicodeDecodeError):
        decode_stored(data)


def test_k07_qa6_a_utf8_text_is_read_unchanged() -> None:
    assert decode_stored("zażółć\r\n".encode()) == "zażółć\r\n"
