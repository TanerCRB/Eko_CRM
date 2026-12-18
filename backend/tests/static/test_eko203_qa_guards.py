"""EKO-2-03 QA: contrasts for the guard changes the task's binaries required.

`test_eko112_k01_custom_provider_image.py::test_k01_no_versioned_artifact_globs_keycloak_lib_internals`
now reads every file under `identity/` as bytes (the second declared guard change, approved
2026-12-18), so the theme PNGs no longer stop it. On the repository it can only pass: nothing
under `identity/` names the path. These contrasts run the same test function against a planted
`identity/` tree, so a narrowing of its scan (binaries skipped, text files skipped) fails here.
"""

from pathlib import Path

import pytest

from tests.static import test_eko112_k01_custom_provider_image as eko112

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FORBIDDEN = b"/opt/keycloak" + b"/lib"


def planted_tree(root: Path, files: dict[str, bytes]) -> Path:
    for relative, content in files.items():
        path = root / "identity" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def run_guard(monkeypatch: pytest.MonkeyPatch, root: Path) -> None:
    monkeypatch.setattr(eko112, "REPO_ROOT", root)
    monkeypatch.setattr(eko112, "tracked_files", lambda: [])
    eko112.test_k01_no_versioned_artifact_globs_keycloak_lib_internals()


def clean_files() -> dict[str, bytes]:
    return {
        "Dockerfile": b"FROM base\nCOPY theme /opt/keycloak/themes/eko-crm\n",
        "themes/eko-crm/login/resources/img/mark.png": PNG_SIGNATURE + b"\x00\xff\xfe IDAT",
    }


def test_qa_eko112_guard_passes_a_clean_tree_holding_a_binary_png(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The premise: a PNG that is not UTF-8 no longer stops the guard."""
    with pytest.raises(UnicodeDecodeError):
        clean_files()["themes/eko-crm/login/resources/img/mark.png"].decode("utf-8")
    run_guard(monkeypatch, planted_tree(tmp_path, clean_files()))


@pytest.mark.parametrize(
    ("relative", "content"),
    [
        pytest.param("Dockerfile", b"FROM base\nCOPY x " + FORBIDDEN + b"/y\n", id="text-file"),
        pytest.param(
            "themes/eko-crm/login/resources/img/mark.png",
            PNG_SIGNATURE + b"\x00\xff\xfe tEXt " + FORBIDDEN + b" \xff",
            id="png-bytes",
        ),
    ],
)
def test_qa_eko112_guard_names_the_forbidden_path_in_a_text_or_binary_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, relative: str, content: bytes
) -> None:
    """One change from the clean tree: the path planted in one file; the guard names that file."""
    files = {**clean_files(), relative: content}
    with pytest.raises(AssertionError) as failure:
        run_guard(monkeypatch, planted_tree(tmp_path, files))
    assert Path(relative).name in str(failure.value)
