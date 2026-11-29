"""EKO-3-12 K-05 (ADR-0002-C4 as restated 2026-10-29; ADR-0005 *Lines of other libraries*): the
protection leaves the released line form, the logging configuration and the levels as they were,
no SQLAlchemy name enters code outside `backend/app/data/`, and the application engine's `echo`
and `echo_pool` stay off.

`log_config(process)` and `LineFormatter`'s lines for a fixed set of records are compared with the
values they held at the base of EKO-3-12 (b0586d9), restated here; `hide_parameters` stays on, and
building an application engine adds no handler to, and sets no level of, any SQLAlchemy logger.

Contrast: a `sqlalchemy.engine` level or filter in `log_config`, or a module outside
`backend/app/data/` that names `sqlalchemy`, fails the matching check.
"""

import copy
import json
import logging
import sys
from typing import Any

import pytest

from app.core.logs import PROCESSES, LineFormatter, log_config
from app.core.settings import Settings
from app.data.database import create_app_engine
from tests.support import source_checks as sc

QUIET = {"level": "WARNING", "handlers": [], "propagate": True}


def base_config(process: str) -> dict[str, Any]:
    """`log_config(process)` at the base of EKO-3-12."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"line": {"()": "app.core.logs.LineFormatter", "process": process}},
        "handlers": {
            "stderr": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stderr",
                "formatter": "line",
            }
        },
        "root": {"level": "WARNING", "handlers": ["stderr"]},
        "loggers": {
            "app": {"level": "INFO", "handlers": [], "propagate": True},
            "uvicorn": QUIET,
            "uvicorn.error": {"level": "INFO", "handlers": [], "propagate": True},
            "uvicorn.access": QUIET,
            "uvicorn.asgi": QUIET,
        },
    }


def raised() -> logging.LogRecord:
    try:
        raise ValueError("a message that is never written")
    except ValueError:
        info = sys.exc_info()
    return record("app.eko312", logging.ERROR, "failed: %s", ("x",), info)


def record(
    name: str, level: int, msg: str, args: tuple[Any, ...], info: Any = None
) -> logging.LogRecord:
    made = logging.LogRecord(name, level, __file__, 1, msg, args, info)
    made.created = 1_795_000_000.123456
    return made


RAISED_AT = raised.__code__.co_firstlineno + 2
# The lines `LineFormatter` wrote for these records at the base of EKO-3-12.
BASE_LINES = [
    (
        record("app.eko312", logging.INFO, "saved %s of %d", ("x", 2)),
        '{"ts":"2026-11-18T11:06:40.123456Z","level":"INFO","process":"%s",'
        '"logger":"app.eko312","event":"message","msg":"saved x of 2"}',
    ),
    (
        record("sqlalchemy.engine.Engine", logging.DEBUG, "Row %r", (("Znacznik", 1),)),
        '{"ts":"2026-11-18T11:06:40.123456Z","level":"DEBUG","process":"%s",'
        '"logger":"sqlalchemy.engine.Engine","event":"message","msg":"Row %%r"}',
    ),
    (
        raised(),
        '{"ts":"2026-11-18T11:06:40.123456Z","level":"ERROR","process":"%s",'
        '"logger":"app.eko312","event":"error","error":"builtins.ValueError",'
        f'"at":"{__name__}:raised:{RAISED_AT}"}}',
    ),
]


@pytest.mark.parametrize("process", PROCESSES)
def test_k05_the_logging_configuration_is_the_bases(process: str) -> None:
    assert log_config(process) == base_config(process)


@pytest.mark.parametrize("process", PROCESSES)
def test_k05_the_line_form_is_the_bases_byte_for_byte(process: str) -> None:
    formatter = LineFormatter(process)
    for made, line in BASE_LINES:
        assert formatter.format(made) == line % process
        json.loads(formatter.format(made))


def test_k05_no_sqlalchemy_name_outside_the_data_layer() -> None:
    assert sc.sqlalchemy_outside_data(sc.repository_sources()) == []


def test_k05_the_application_engine_keeps_echo_off_and_parameters_hidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_DB_PASSWORD", "synthetic-eko312")
    monkeypatch.setenv("APP_DB_POOL_SIZE", "1")
    monkeypatch.setenv("APP_DB_MAX_OVERFLOW", "0")
    named = ("sqlalchemy", "sqlalchemy.engine", "sqlalchemy.engine.Engine", "sqlalchemy.pool")
    before = {n: (logging.getLogger(n).level, list(logging.getLogger(n).handlers)) for n in named}
    engine = create_app_engine(Settings())
    try:
        assert not engine.echo
        assert not engine.pool.echo
        assert engine.hide_parameters is True
        after = {
            n: (logging.getLogger(n).level, list(logging.getLogger(n).handlers)) for n in named
        }
        assert after == before
    finally:
        engine.dispose()


def test_k05_contrast_a_sqlalchemy_entry_in_the_configuration_fails() -> None:
    for entry in ({"level": "WARNING"}, {"filters": ["rows"]}):
        changed = copy.deepcopy(log_config("backend"))
        changed["loggers"]["sqlalchemy.engine"] = entry
        assert changed != base_config("backend")


def test_k05_contrast_a_sqlalchemy_name_outside_the_data_layer_fails() -> None:
    for path in ("backend/app/core/logs.py", "backend/app/main.py", "backend/app/worker.py"):
        assert sc.sqlalchemy_outside_data({path: 'logging.getLogger("sqlalchemy.engine")\n'})
    assert sc.sqlalchemy_outside_data({"backend/app/data/x.py": "import sqlalchemy\n"}) == []
