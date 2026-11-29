"""EKO-3-12 K-02, process half: an application engine built in a fresh interpreter as `worker`
builds its own (`Database.from_settings` over the process's settings), with `worker`'s logging
installed before or after the engine, reads the ad-hoc row of `eko312_probe.held` by a scalar, a
first-row and a full fetch with every logger at DEBUG, and prints counts only, never a value.

Run by `test_eko312_k02_every_table_and_every_engine_construction.py` as
`python -m tests.runtime.eko312.engine_probe <order> <on|off>`; `off` replaces only the
protection, as the in-process contrast does.
"""

import json
import logging
import sys

from app.core.logs import install_process_logging
from app.core.settings import Settings, load_settings
from app.data import database as database_module
from app.data.database import Database
from tests.runtime.eko312.conftest import (
    ADHOC_READ,
    ADHOC_VALUE,
    engine_records,
    forms,
    leaks,
    present_loggers,
    row_records,
)

ORDERS = ("logging-then-engine", "engine-then-logging")


class Kept(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=1)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def build(order: str) -> Database:
    if order == ORDERS[0]:
        install_process_logging("worker")
        return Database.from_settings(load_settings(Settings))
    database = Database.from_settings(load_settings(Settings))
    install_process_logging("worker")
    return database


def main(order: str, protection: str) -> dict[str, int]:
    if order not in ORDERS or protection not in ("on", "off"):
        raise SystemExit(f"usage: engine_probe {{{'|'.join(ORDERS)}}} {{on|off}}")
    if protection == "off":
        database_module.hide_result_rows = lambda engine: None
    database = build(order)
    kept = Kept()
    logging.root.addHandler(kept)
    for logger in present_loggers():
        logger.setLevel(logging.DEBUG)
    at_debug = all(logger.getEffectiveLevel() <= logging.DEBUG for logger in present_loggers())
    fetched = []
    try:
        with database.engine.connect() as connection:
            fetched.append(connection.execute(ADHOC_READ).scalar())
            fetched.append(connection.execute(ADHOC_READ).first())
            fetched.append(connection.execute(ADHOC_READ).all())
    finally:
        database.dispose()
        logging.root.removeHandler(kept)
    leaking = {id(r) for r in kept.records if leaks([r], forms(ADHOC_VALUE))}
    return {
        "records": len(kept.records),
        "engine_records": len(engine_records(kept.records)),
        "row_records": len(row_records(kept.records)),
        "leaking_records": len(leaking),
        "at_debug": int(at_debug),
        "fetched": sum(1 for value in fetched if value),
    }


if __name__ == "__main__":
    sys.stdout.write(json.dumps(main(*sys.argv[1:3])) + "\n")
