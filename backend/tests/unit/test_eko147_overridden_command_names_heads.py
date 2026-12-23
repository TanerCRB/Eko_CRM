"""EKO-1-47 (#127): on a branched tree every refused overridden command names every head.

A destination Alembic can resolve on a two-head tree (`upgrade heads`, a sibling's identifier,
`stamp heads`, `downgrade base`) passes `destination()` and used to die at `run_upgrade()`'s
unwrapped tree read, which the module wrapper logs as a nameless `migrate failed`. Each now refuses
with the same "migrate refused:" line the pinned `upgrade head` gives (EKO-1-24), before any engine.
The contrast runs the same commands on a one-head tree: they keep their own refusal texts. The
real env.py runs through Alembic's command API, as in `test_eko124_migrate_branched_tree_refusal`.
"""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy
from alembic import command
from alembic.config import Config

from app.data import schema_revision
from tests.support.repo import REPO_ROOT
from tests.unit.conftest import SYNTHETIC_PASSWORD, closed_local_port

MIGRATIONS = REPO_ROOT / "backend" / "migrations"
SHIPPED_VERSIONS = MIGRATIONS / "versions"
FIXTURE_REVISIONS = REPO_ROOT / "backend" / "tests" / "runtime" / "revisions"
HEADS_LINE = "migrate refused: the code's tree has 2 heads: ['t_sibling_a', 't_sibling_b']"

OVERRIDDEN: dict[str, Callable[[Config], None]] = {
    "upgrade-heads": lambda config: command.upgrade(config, "heads"),
    "upgrade-sibling": lambda config: command.upgrade(config, "t_sibling_a"),
    "stamp-heads": lambda config: command.stamp(config, "heads"),
    "downgrade-base": lambda config: command.downgrade(config, "base"),
}


@pytest.fixture
def engines(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    for name, value in {
        "APP_DB_HOST": "127.0.0.1",
        "APP_DB_PORT": str(closed_local_port()),
        "APP_DB_POOL_SIZE": "1",
        "APP_DB_MAX_OVERFLOW": "0",
        "APP_DB_CONNECT_TIMEOUT_SECONDS": "1",
        "MIGRATION_ADVISORY_LOCK_KEY": "424242",
        "MIGRATION_LOCK_TIMEOUT_SECONDS": "5",
        "MIGRATION_STATEMENT_TIMEOUT_SECONDS": "30",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("APP_DB_PASSWORD", SYNTHETIC_PASSWORD)
    created: list[str] = []
    real = sqlalchemy.create_engine

    def recording(*args: Any, **kwargs: Any) -> Any:
        created.append("engine")
        return real(*args, **kwargs)

    # env.py is executed afresh by Alembic and imports create_engine from sqlalchemy each time.
    monkeypatch.setattr(sqlalchemy, "create_engine", recording)
    return created


def tree_config(monkeypatch: pytest.MonkeyPatch, root: Path, *added: str) -> Config:
    """The shipped revisions plus `added`, one tree both views see (Alembic's and the code's)."""
    versions = root / "versions"
    versions.mkdir()
    for path in sorted(SHIPPED_VERSIONS.glob("*.py")):
        shutil.copyfile(path, versions / path.name)
    for name in added:
        shutil.copyfile(FIXTURE_REVISIONS / name, versions / name)
    monkeypatch.setattr(schema_revision, "VERSIONS_DIR", versions)
    # No file name, so env.py does not reconfigure logging inside the test process.
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("path_separator", "os")
    config.set_main_option("version_locations", str(versions))
    return config


def refusal(run: Callable[[Config], None], config: Config) -> str:
    with pytest.raises(SystemExit) as stopped:
        run(config)
    return str(stopped.value.code)


@pytest.mark.parametrize("case", sorted(OVERRIDDEN))
def test_eko147_k02_overridden_command_on_two_heads_names_every_head(
    engines: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path, case: str
) -> None:
    config = tree_config(monkeypatch, tmp_path, "t_sibling_a.py", "t_sibling_b.py")
    assert refusal(OVERRIDDEN[case], config) == HEADS_LINE
    assert engines == []


def test_eko147_k02_contrast_pinned_upgrade_head_line_is_unchanged(
    engines: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = tree_config(monkeypatch, tmp_path, "t_sibling_a.py", "t_sibling_b.py")
    assert refusal(lambda c: command.upgrade(c, "head"), config) == HEADS_LINE
    assert engines == []


@pytest.mark.parametrize(
    ("case", "line"),
    [
        ("upgrade-heads", "migrate refused: it upgrades only to the code's head (t_sibling_a)"),
        ("stamp-heads", "migrate refused: it upgrades only to the code's head (t_sibling_a)"),
        ("downgrade-base", "migrate refused: it upgrades only to the code's head (t_sibling_a)"),
        ("upgrade-sibling", None),
    ],
)
def test_eko147_k02_contrast_one_head_tree_keeps_its_own_refusals(
    engines: list[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    case: str,
    line: str | None,
) -> None:
    config = tree_config(monkeypatch, tmp_path, "t_sibling_a.py")
    if line is None:
        # The code's own head: the command reaches the (closed) database port.
        with pytest.raises(sqlalchemy.exc.OperationalError):
            OVERRIDDEN[case](config)
        assert engines == ["engine"]
        return
    assert refusal(OVERRIDDEN[case], config) == line
    assert engines == []


def test_eko147_k02_edge_three_heads_named_on_an_overridden_command(
    engines: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = tree_config(monkeypatch, tmp_path, "t_sibling_a.py", "t_sibling_b.py", "t_next.py")
    message = refusal(OVERRIDDEN["upgrade-heads"], config)
    assert message.startswith("migrate refused: the code's tree has 3 heads:"), message
    for head in ("t_sibling_a", "t_sibling_b", "t_next"):
        assert head in message, message
    assert engines == []
