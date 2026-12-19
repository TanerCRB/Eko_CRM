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


# Q-A6 A (EKO-2-03, gate 1 2026-12-17) as amended by the human on 2026-12-18 (B-01/R-03,
# Issue #401), a declared guard change. A PNG or JPEG image is admitted only on the two paths
# that hold images by decision (the login theme and dated evidence); only its text-bearing
# parts are scanned (PNG tEXt, zTXt and iTXt, deflated ones decompressed; JPEG APPn and COM
# segments), never its pixel or entropy-coded bytes. A malformed image, an image elsewhere and
# any other file that is not UTF-8 still fail.
IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")
IMAGE_PATHS = ("identity/themes/eko-crm/", "docs/evidence/")
INFLATE_LIMIT = 16 * 1024 * 1024


def inflate(data: bytes) -> bytes:
    inflater = zlib.decompressobj()
    try:
        out = inflater.decompress(data, INFLATE_LIMIT)
    except zlib.error as error:
        raise ValueError(f"malformed image: {error}") from error
    if inflater.unconsumed_tail or not inflater.eof:
        raise ValueError("malformed image: a text chunk does not inflate completely")
    return out


def png_texts(data: bytes) -> list[str]:
    """The keyword and text of every tEXt, zTXt and iTXt chunk of a well-formed PNG."""
    texts: list[str] = []
    index = len(IMAGE_MAGIC[0])
    kinds: list[bytes] = []
    while index < len(data):
        if index + 12 > len(data):
            raise ValueError("malformed image: truncated PNG chunk")
        (length,) = struct.unpack(">I", data[index : index + 4])
        kind = data[index + 4 : index + 8]
        end = index + 12 + length
        if end > len(data):
            raise ValueError("malformed image: PNG chunk longer than the file")
        body = data[index + 8 : index + 8 + length]
        (crc,) = struct.unpack(">I", data[end - 4 : end])
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            raise ValueError(f"malformed image: PNG chunk {kind!r} fails its CRC")
        kinds.append(kind)
        if kind == b"tEXt":
            texts.append(body.decode("latin-1"))
        elif kind == b"zTXt":
            keyword, _, rest = body.partition(b"\x00")
            if not rest or rest[0] != 0:
                raise ValueError("malformed image: zTXt compression method")
            texts += [keyword.decode("latin-1"), inflate(rest[1:]).decode("latin-1")]
        elif kind == b"iTXt":
            keyword, _, rest = body.partition(b"\x00")
            if len(rest) < 2:
                raise ValueError("malformed image: short iTXt chunk")
            flag, rest = rest[0], rest[2:]
            language, _, rest = rest.partition(b"\x00")
            translated, _, text = rest.partition(b"\x00")
            payload = inflate(text) if flag else text
            texts += [
                part.decode("utf-8", "replace") for part in (keyword, language, translated, payload)
            ]
        index = end
        if kind == b"IEND":
            break
    if not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND" or index != len(data):
        raise ValueError("malformed image: PNG not IHDR first, IEND last and nothing after")
    return texts


def jpeg_texts(data: bytes) -> list[str]:
    """The payload of every APPn and COM segment of a well-formed JPEG."""
    texts: list[str] = []
    index = 2
    while True:
        if index + 2 > len(data) or data[index] != 0xFF:
            raise ValueError("malformed image: JPEG marker expected")
        marker = data[index + 1]
        if marker == 0xFF:
            index += 1
            continue
        if marker == 0xD9:
            if index + 2 != len(data):
                raise ValueError("malformed image: bytes after the JPEG end")
            return texts
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            index += 2
            continue
        if index + 4 > len(data):
            raise ValueError("malformed image: truncated JPEG segment")
        (length,) = struct.unpack(">H", data[index + 2 : index + 4])
        end = index + 2 + length
        if length < 2 or end > len(data):
            raise ValueError("malformed image: JPEG segment longer than the file")
        if 0xE0 <= marker <= 0xEF or marker == 0xFE:
            texts.append(data[index + 4 : end].decode("latin-1"))
        index = end
        if marker == 0xDA:
            # Entropy-coded data runs to the next marker that is not a stuffed or RST byte.
            while index < len(data) - 1 and not (
                data[index] == 0xFF and data[index + 1] not in (0x00, *range(0xD0, 0xD8))
            ):
                index += 1
            if index >= len(data) - 1:
                raise ValueError("malformed image: JPEG scan without an end")


def decode_stored(data: bytes, path: str) -> str:
    """A stored file as text for the line scans. An image (PNG or JPEG magic) on one of
    IMAGE_PATHS yields only its text-bearing parts, one per line; everything else must be
    UTF-8. A malformed image raises ValueError; an image elsewhere and any other file that is
    not UTF-8 raise UnicodeDecodeError."""
    if data.startswith(IMAGE_MAGIC) and path.startswith(IMAGE_PATHS):
        texts = png_texts(data) if data.startswith(IMAGE_MAGIC[0]) else jpeg_texts(data)
        return "\n".join(texts)
    return data.decode("utf-8")


def at_base(path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{merge_base()}:{path}"],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    if result.returncode != 0:
        return None
    text = decode_stored(result.stdout, path)
    if result.stdout.startswith(IMAGE_MAGIC):
        return text
    # As the former text-mode read did (universal newlines).
    return text.replace("\r\n", "\n").replace("\r", "\n")


def in_worktree(path: str) -> str | None:
    """The file as Git would store it: CRLF from a Windows checkout normalised (`text=auto`);
    an image (see `decode_stored`) yields its text-bearing parts unchanged."""
    file = REPO_ROOT / path
    if not file.is_file():
        return None
    data = file.read_bytes()
    text = decode_stored(data, path)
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


# Q-A6 A as amended (B-01/R-03, human decision on Issue #401, 2026-12-18): an image is
# admitted only on the two image paths, only its text-bearing parts are scanned, and nothing
# else that is not UTF-8 is read ---------------------------------------------------------------

THEME_IMAGE = "identity/themes/eko-crm/login/resources/img/x.png"
EVIDENCE_IMAGE = "docs/evidence/EKO-2-03/x.png"


def chunk(kind: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(kind + body) & 0xFFFFFFFF
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def png(*extra: bytes, pixels: bytes = b"\x00\xff") -> bytes:
    """A minimal 1x1 PNG with `extra` chunks before its IDAT."""
    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return (
        IMAGE_MAGIC[0]
        + chunk(b"IHDR", header)
        + b"".join(extra)
        + chunk(b"IDAT", pixels)
        + chunk(b"IEND", b"")
    )


def png_with_text_chunk(text: bytes) -> bytes:
    """A minimal PNG whose tEXt chunk holds `text`."""
    return png(chunk(b"tEXt", b"Comment\x00" + text + b" \xff\xfe"))


def jpeg(*segments: bytes, entropy: bytes = b"\x12\x34") -> bytes:
    """A minimal JPEG: SOI, `segments`, one SOS with entropy data, EOI."""

    def segment(marker: int, body: bytes) -> bytes:
        return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body

    sos = segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
    return b"\xff\xd8" + b"".join(segments) + sos + entropy + b"\xff\xd9"


def jpeg_segment(marker: int, body: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(body) + 2) + body


def scan(path: str, data: bytes) -> list[str]:
    return rc.personal_data({path: decode_stored(data, path).split("\n")})


# Built, never written: a contiguous NIP-shaped value on this line would trip the guard itself.
PLANTED_NIP = ("12345" + "67890").encode("ascii")


@pytest.mark.parametrize("path", [THEME_IMAGE, EVIDENCE_IMAGE])
def test_k07_qa6_a_nip_planted_in_a_png_text_chunk_is_found(path: str) -> None:
    image = png_with_text_chunk(PLANTED_NIP)
    with pytest.raises(UnicodeDecodeError):
        image.decode("utf-8")
    assert scan(path, image) == [f"{path}: NIP-shaped value"]
    assert scan(path, png_with_text_chunk(b"synthetic")) == []


def test_k07_qa6_a_nip_in_a_ztxt_chunk_is_found() -> None:
    body = b"Comment\x00\x00" + zlib.compress(b"kontakt " + PLANTED_NIP)
    assert PLANTED_NIP not in png(chunk(b"zTXt", body)), "premise: the value is deflated"
    assert scan(EVIDENCE_IMAGE, png(chunk(b"zTXt", body))) == [
        f"{EVIDENCE_IMAGE}: NIP-shaped value"
    ]


@pytest.mark.parametrize("compressed", [False, True], ids=["plain", "deflated"])
def test_k07_qa6_a_nip_in_an_itxt_chunk_is_found(compressed: bool) -> None:
    text = b"kontakt " + PLANTED_NIP
    payload = zlib.compress(text) if compressed else text
    body = b"Comment\x00" + bytes([int(compressed), 0]) + b"pl\x00Komentarz\x00" + payload
    assert scan(THEME_IMAGE, png(chunk(b"iTXt", body))) == [f"{THEME_IMAGE}: NIP-shaped value"]


@pytest.mark.parametrize("marker", [0xE1, 0xEF, 0xFE], ids=["app1", "app15", "com"])
def test_k07_qa6_a_nip_in_jpeg_metadata_is_found(marker: int) -> None:
    image = jpeg(jpeg_segment(marker, b"Exif\x00 " + PLANTED_NIP))
    path = "docs/evidence/EKO-2-03/x.jpg"
    assert scan(path, image) == [f"{path}: NIP-shaped value"]
    assert scan(path, jpeg(jpeg_segment(marker, b"synthetic"))) == []


# Entropy-coded bytes that read as an e-mail address outside the reserved domains: the R-03
# false positive of the former raw-byte scan.
# Built, never written whole: the joined value on one line would trip the guard itself.
ENTROPY = b"\x8f\x02%d" + b"@" + b"5.kCd\x91\x00"


def test_k07_qa6_a_pixel_and_entropy_bytes_are_not_scanned() -> None:
    raw_png = png(pixels=ENTROPY)
    assert rc.personal_data({"x.png": [raw_png.decode("latin-1")]}) != [], (
        "premise: the same bytes scanned raw are a false hit"
    )
    assert scan(EVIDENCE_IMAGE, raw_png) == []
    raw_jpeg = jpeg(entropy=ENTROPY.replace(b"\xff", b""))
    assert rc.personal_data({"x.jpg": [raw_jpeg.decode("latin-1")]}) != []
    assert scan("docs/evidence/EKO-2-03/x.jpg", raw_jpeg) == []


@pytest.mark.parametrize(
    "path",
    [
        "docs/prototype/P2/screenshots/x.png",
        "backend/tests/fixtures/x.png",
        "identity/themes/other/x.png",
        "identity/x.png",
        "frontend/public/x.png",
        "docs/evidenceX/x.png",
    ],
)
def test_k07_qa6_a_an_image_outside_the_two_paths_still_fails(path: str) -> None:
    with pytest.raises(UnicodeDecodeError):
        decode_stored(png_with_text_chunk(b"synthetic"), path)
    with pytest.raises(UnicodeDecodeError):
        decode_stored(jpeg(), path)


@pytest.mark.parametrize(
    "data",
    [
        png()[:-4] + b"\x00\x00\x00\x00",  # IEND with a wrong CRC
        png() + b"trailing",  # bytes after IEND
        png()[:-12],  # no IEND
        IMAGE_MAGIC[0] + b"\x00\x00\xff\xffIHDR",  # a chunk longer than the file
        png(chunk(b"zTXt", b"Comment\x00\x00not deflated")),
        jpeg()[:-2],  # no EOI
        jpeg() + b"trailing",
        b"\xff\xd8\xff\xe1\x00\x40short",  # a segment longer than the file
    ],
    ids=[
        "png-bad-crc", "png-trailing", "png-no-iend", "png-overlong-chunk", "png-bad-ztxt",
        "jpeg-no-eoi", "jpeg-trailing", "jpeg-overlong-segment",
    ],
)  # fmt: skip
def test_k07_qa6_a_a_malformed_image_still_fails(data: bytes) -> None:
    with pytest.raises(ValueError):
        decode_stored(data, EVIDENCE_IMAGE)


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
    for path in (EVIDENCE_IMAGE, "x.bin"):
        with pytest.raises(UnicodeDecodeError):
            decode_stored(data, path)


def test_k07_qa6_a_utf8_text_is_read_unchanged() -> None:
    for path in ("x.txt", EVIDENCE_IMAGE):
        assert decode_stored("zażółć\r\n".encode(), path) == "zażółć\r\n"


def test_k07_qa6_a_the_committed_images_yield_only_their_text_chunks() -> None:
    """Live premise: every committed theme and evidence image is admitted and well-formed;
    the renderer and the screenshots keep no text chunk, so nothing is scanned from them."""
    images = sorted(
        path
        for prefix in ("identity/themes/eko-crm", "docs/evidence")
        for path in (REPO_ROOT / prefix).rglob("*")
        if path.suffix.lower() in (".png", ".jpg", ".jpeg")
    )
    assert images
    for path in images:
        relative = path.relative_to(REPO_ROOT).as_posix()
        assert decode_stored(path.read_bytes(), relative) == "", relative
