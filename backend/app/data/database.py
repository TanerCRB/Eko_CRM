"""Engine construction and the readiness probe; the bounded pool every application engine uses."""

import logging
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.log import InstanceLogger

from app.core.settings import Settings

logger = logging.getLogger(__name__)

POOL_TIMEOUT_SECONDS = 0.5


def database_url(settings: Settings) -> URL:
    return URL.create(
        "postgresql+psycopg",
        username=settings.app_db_user,
        password=settings.app_db_password.get_secret_value(),
        host=settings.app_db_host,
        port=settings.app_db_port,
        database=settings.app_db_name,
    )


def connect_args(settings: Settings) -> dict[str, object]:
    # Session time zone UTC for every application connection (ADR-0002).
    return {
        "connect_timeout": settings.app_db_connect_timeout_seconds,
        "options": "-c timezone=UTC",
    }


class _RowValueFreeLogger(InstanceLogger):
    """An application engine's logger: a record below INFO keeps its format string and loses its
    arguments, so a result row (`Row %r`) never enters a record at any level a logger is set to.

    Statement records (INFO) are untouched: their SQL text holds bound parameters only, and
    `hide_parameters` keeps the parameters out (EKO-3-12, G-1 A). Levels, handlers and the
    logger's name are the underlying logger's, so no logging configuration changes.
    """

    __slots__ = ()

    def __init__(self, logger: logging.Logger) -> None:
        # Not InstanceLogger.__init__: it adds a stdout handler to a logger that has none.
        self.echo = False
        self.logger = logger

    # Any: the signature SQLAlchemy's InstanceLogger.log declares and calls.
    def log(self, level: int, msg: str, *args: Any, **kwargs: Any) -> None:
        if not self.logger.isEnabledFor(level):
            return
        # Two frames of this wrapper (InstanceLogger.debug and this method) sit above the caller.
        kwargs["stacklevel"] = kwargs.get("stacklevel", 1) + 2
        if level < logging.INFO:
            self.logger.log(level, msg, **kwargs)
        else:
            self.logger.log(level, msg, *args, **kwargs)

    def isEnabledFor(self, level: int) -> bool:
        return self.logger.isEnabledFor(level)

    def getEffectiveLevel(self) -> int:
        return self.logger.getEffectiveLevel()


def hide_result_rows(engine: Engine) -> None:
    """No value of a row the engine returns reaches a log record, whatever the table and whatever
    level a logger is set to (ADR-0005, EKO-3-12 C-1 A, C-2 A). Set on the engine itself, so it
    holds in every process that builds one, before or after its logging is installed."""
    held = engine.logger
    engine.logger = _RowValueFreeLogger(held if isinstance(held, logging.Logger) else held.logger)


def create_app_engine(settings: Settings) -> Engine:
    engine = create_engine(
        database_url(settings),
        pool_size=settings.app_db_pool_size,
        max_overflow=settings.app_db_max_overflow,
        # ADR-0002 addendum of 2026-11-02 (G-6 A): the total wait for one checkout.
        pool_timeout=POOL_TIMEOUT_SECONDS,
        pool_pre_ping=True,
        # Statement parameters are customer values (ADR-0005): never in a log line or a
        # driver error's text, whatever level a logger is set to.
        hide_parameters=True,
        connect_args=connect_args(settings),
    )
    hide_result_rows(engine)
    return engine


class Database:
    """The application database as the layers above `data` see it: no SQLAlchemy type leaks out."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @classmethod
    def from_settings(cls, settings: Settings) -> "Database":
        return cls(create_app_engine(settings))

    @property
    def engine(self) -> Engine:
        """For the modules of `data` only."""
        return self._engine

    def is_reachable(self) -> bool:
        try:
            with self._engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            # The type only: driver messages name hosts and roles.
            logger.warning("database unreachable: %s", type(exc).__name__)
            return False
        return True

    def dispose(self) -> None:
        self._engine.dispose()
