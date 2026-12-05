"""The Google adapter: the one implementation of `app.integrations.calendar` (EKO-5-01; the
EKO-5-01 ADR-0006 addendum draft, section 1). Only `app/main.py` and `app/worker.py` import it."""

from app.integrations.google.provider import Endpoints, GoogleCalendarProvider, http_client

__all__ = ["Endpoints", "GoogleCalendarProvider", "http_client"]
