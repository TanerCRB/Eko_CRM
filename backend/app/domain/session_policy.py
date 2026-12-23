"""Session and login-transaction limits chosen at gate 1 of EKO-2-01 (ADR-0003 addendum of
2026-11-02, G-1 A; ADR-0003 *Browser flow*; ADR-0005 *Retention*)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

IDLE_LIMIT = timedelta(minutes=30)
ABSOLUTE_LIMIT = timedelta(hours=10)
LOGIN_TRANSACTION_VALIDITY = timedelta(minutes=10)
# Open (unexpired, unconsumed) login transactions at once (Security Auditor B-01). About 50 staff
# start a few logins each per ten minutes; 1000 leaves that twentyfold room while bounding what
# anonymous callers can make persist to about 2.4 MB (a row is at most ~2.4 KB).
OPEN_LOGIN_TRANSACTION_LIMIT = 1000
# Open login transactions at once from one client address (EKO-2-05, #170, B-03), so that one
# source cannot hold the cap above: an office behind one address keeps about fifty staff starting
# logins together, and a caller filling the cap needs at least 17 addresses.
OPEN_LOGIN_TRANSACTIONS_PER_ADDRESS_LIMIT = 60
# Retention bounds count from creation; "no later than" includes the bound (ADR-0005).
SESSION_RETENTION = ABSOLUTE_LIMIT
LOGIN_TRANSACTION_RETENTION = timedelta(hours=1)


@dataclass(frozen=True)
class SessionTimes:
    created_at: datetime
    last_used_at: datetime

    def usable_at(self, now: datetime) -> bool:
        """Works immediately before each deadline; refused at and after it."""
        return now < self.created_at + ABSOLUTE_LIMIT and now < self.last_used_at + IDLE_LIMIT


def login_transaction_valid_at(created_at: datetime, now: datetime) -> bool:
    return now < created_at + LOGIN_TRANSACTION_VALIDITY
