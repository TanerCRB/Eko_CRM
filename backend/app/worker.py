"""Entry point of the `worker` service (ADR-0006): `python -m app.worker`.

It never runs migrations; at start, in the main process, it refuses a database revision other than
its code's head or a recorded descendant (ADR-0006-C13, ADR-0004 addendum 2026-10-29). Its jobs are
retention (ADR-0005 *Retention*): sessions and login transactions (EKO-2-01), and staff
display-name copies (EKO-3-08); and, since EKO-5-01, the calendar jobs: the purge of link
transactions, the link check and the revocation retry (`app.services.calendar_link_jobs`).

It is the worker's composition point (the EKO-5-01 ADR-0006 addendum draft, section 1): it builds
the one calendar provider and hands it inward; nothing else the worker runs names the provider.
"""

import logging
import signal
import sys
import threading
from types import FrameType

from app.core.clock import Clock, SystemClock
from app.core.crypto import Sealer
from app.core.logs import install_process_logging
from app.core.settings import CalendarSettings, Settings, load_settings
from app.data.calendar_links import CalendarLinkStore
from app.data.database import Database
from app.data.schema_revision import refuse_unless_servable
from app.integrations.calendar import CalendarProvider
from app.integrations.google import GoogleCalendarProvider
from app.integrations.google import http_client as calendar_http_client
from app.services.calendar_link_jobs import LinkJobs
from app.services.retention import run_once

logger = logging.getLogger("app.worker")

# The first sweep runs this long after start, so a stop requested at once touches no database.
FIRST_SWEEP_AFTER_SECONDS = 1.0


def run(
    stop: threading.Event, clock: Clock | None = None, provider: CalendarProvider | None = None
) -> int:
    settings = load_settings(Settings)
    calendar = load_settings(CalendarSettings)
    database = Database.from_settings(settings)
    clock = clock or SystemClock()
    calendar_http = calendar_http_client()
    if provider is None:
        # The worker never exchanges a code, so its provider has no callback address.
        provider = GoogleCalendarProvider.from_settings(calendar, calendar_http, redirect_uri=None)
    jobs = LinkJobs(CalendarLinkStore(database), provider, Sealer(calendar.token_key()))
    logger.info("worker started")
    try:
        wait = FIRST_SWEEP_AFTER_SECONDS
        while not stop.wait(wait):
            wait = min(run_once(database, clock), jobs.run_once(clock.now()))
    finally:
        calendar_http.close()
        database.dispose()
    logger.info("worker stopping")
    return 0


def main() -> None:
    install_process_logging("worker")
    refuse_unless_servable(load_settings(Settings), "worker")
    stop = threading.Event()

    def _request_stop(signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    sys.exit(run(stop))


if __name__ == "__main__":
    main()
