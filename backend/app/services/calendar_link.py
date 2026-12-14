"""Linking a calendar (EKO-5-01; ACC-2, VIS-8): start, completion, status and unlink of the
caller's own link (ADR-0006 *Who links*, *OAuth flow and scope*, *Token storage*; the EKO-5-01
ADR-0006 addendum draft, sections 1 to 4 and 6).

Each case receives the owner's subject, which `app.domain.calendar_link.link_owner` takes from the
session's caller, never from a request value, and the calendar provider `main.py` built; nothing
here builds or names a provider. Every instant comes from the injected clock (ADR-0002-C13).

A completion is accepted only for the session that started the transaction, with the `state` it
was given, at most once, within 10 minutes, and for a grant of exactly the provider's decided
scopes; anything else stores nothing, and a grant already exchanged is revoked. The credential is
stored only sealed under the token key, bound to its owner's subject. A status read sends nothing
to the provider. An unlink revokes the grant and removes the link once the provider confirms or
answers that the grant is gone; an unconfirmed revocation is left to the worker's retry job
(`app.services.calendar_link_jobs`), and the kept credential is used for nothing else.

Since EKO-5-03 the owner asks for a page-open read of their own calendar (the EKO-5-03 addendum
draft, section 6): it is queued for the worker, which polls the calendar; nothing here calls the
provider for it. The status read also reports the instant of the owner's last completed read.
"""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.clock import Clock
from app.core.crypto import SealBroken, Sealer, digest, new_opaque, new_verifier, pkce_challenge
from app.data.calendar_links import CalendarLinkStore, ReadRequest, UnlinkStart
from app.data.sessions import StorageUnavailable
from app.domain.calendar_link import (
    FIRST_RETRY,
    READ_LIMIT,
    LinkRefused,
    LinkState,
    LinkStatus,
    ProviderDown,
    TryLater,
    Withdrawal,
    retry_wait,
    status_of,
    transaction_valid_at,
)
from app.integrations.calendar import CalendarProvider, GrantRefused, ProviderUnavailable

logger = logging.getLogger(__name__)


def _credential_context(owner_subject: str) -> str:
    """Associated data of a sealed credential: a ciphertext copied to another owner's row does
    not open there."""
    return "calendar-link:" + hashlib.sha256(owner_subject.encode("utf-8")).hexdigest()


def _verifier_context(state_hash: str) -> str:
    return "calendar-link-transaction:" + state_hash


def seal_credential(sealer: Sealer, owner_subject: str, credential: str) -> bytes:
    return sealer.seal(credential.encode("utf-8"), _credential_context(owner_subject))


def open_credential(sealer: Sealer, owner_subject: str, sealed: bytes) -> str:
    """Raises `SealBroken` when the key in use does not open it (ADR-0006-C3)."""
    return sealer.open(sealed, _credential_context(owner_subject)).decode("utf-8")


def _withdraw_quietly(provider: CalendarProvider, revocable: str) -> None:
    """A grant that is not kept: one revocation, its outcome only logged, since nothing is
    stored that a retry could use (ADR-0006 *Scope*)."""
    try:
        provider.revoke(revocable)
    except GrantRefused:
        return
    except ProviderUnavailable:
        logger.warning("a refused grant could not be revoked; it is not kept")


def start(
    store: CalendarLinkStore,
    provider: CalendarProvider,
    sealer: Sealer,
    clock: Clock,
    owner_subject: str,
    session_hash: str,
) -> str:
    """A link transaction bound to this session; the provider's consent URL."""
    found = store.find(owner_subject)
    if found is not None and found.state == LinkState.UNLINKED:
        raise TryLater
    state, verifier = new_opaque(), new_verifier()
    state_hash = digest(state)
    store.add_transaction(
        owner_subject,
        session_hash,
        state_hash,
        sealer.seal(verifier.encode("ascii"), _verifier_context(state_hash)),
        clock.now(),
    )
    return provider.consent_url(state, pkce_challenge(verifier))


def complete(
    store: CalendarLinkStore,
    provider: CalendarProvider,
    sealer: Sealer,
    clock: Clock,
    owner_subject: str,
    session_hash: str,
    code: str,
    state: str,
) -> LinkStatus:
    """The link stored; its status: "linked", or "held" for an owner with a confirmed event
    record (EKO-5-02, C-3 A)."""
    state_hash = digest(state)
    taken = store.take_transaction(owner_subject, state_hash)
    if taken is None:
        store.discard_transactions(owner_subject, session_hash)
        raise LinkRefused
    if not hmac.compare_digest(taken.session_hash, session_hash):
        raise LinkRefused
    now = clock.now()
    if not transaction_valid_at(now - taken.created_at):
        raise LinkRefused
    found = store.find(owner_subject)
    if found is not None and found.state == LinkState.UNLINKED:
        raise TryLater
    try:
        verifier = sealer.open(taken.verifier, _verifier_context(state_hash)).decode("ascii")
    except SealBroken:
        raise LinkRefused from None
    try:
        grant = provider.exchange(code, verifier)
    except GrantRefused:
        raise LinkRefused from None
    except ProviderUnavailable:
        raise ProviderDown from None
    if grant.credential is None or grant.scopes != provider.scopes:
        logger.info("a grant other than exactly the decided scope was refused")
        _withdraw_quietly(provider, grant.revocable)
        raise LinkRefused
    granted = " ".join(sorted(grant.scopes))
    sealed = seal_credential(sealer, owner_subject, grant.credential)
    try:
        stored = store.store(owner_subject, sealed, granted, now)
    except StorageUnavailable:
        # A grant the database never received is not left behind at the provider.
        _withdraw_quietly(provider, grant.revocable)
        raise
    if stored is None:
        # An unlink of this owner began between the check above and the write.
        _withdraw_quietly(provider, grant.revocable)
        raise TryLater
    logger.info("calendar link made, %s", stored.value)
    return status_of(stored)


def status(store: CalendarLinkStore, owner_subject: str) -> LinkStatus:
    """The caller's own status, from the database only: no request reaches the provider."""
    found = store.find(owner_subject)
    return status_of(None if found is None else found.state)


@dataclass(frozen=True)
class LinkRead:
    """The caller's own status and the instant its last poll completed, None before the first."""

    status: LinkStatus
    last_read_at: datetime | None


def status_and_last_read(store: CalendarLinkStore, owner_subject: str) -> LinkRead:
    """The caller's own status and the instant of its last completed read (EKO-5-03, Q-A4 A), from
    the database only: no request reaches the provider."""
    found = store.find(owner_subject)
    if found is None:
        return LinkRead(status_of(None), None)
    return LinkRead(status_of(found.state), found.last_used_at)


def request_read(store: CalendarLinkStore, clock: Clock, owner_subject: str) -> ReadRequest:
    """A page-open read of the caller's own calendar, queued for the worker unless the caller has
    no working link or asked within the last 30 seconds, from any session (EKO-5-03, Q-A3 A).
    Whether a read was started, and the instant of the request a completed read must reach."""
    return store.request_read(owner_subject, clock.now(), READ_LIMIT)


def unlink(
    store: CalendarLinkStore,
    provider: CalendarProvider,
    sealer: Sealer,
    clock: Clock,
    owner_subject: str,
) -> Withdrawal:
    now = clock.now()
    begun = store.begin_unlink(owner_subject, now + FIRST_RETRY, now)
    if begun.outcome in (UnlinkStart.NO_LINK, UnlinkStart.NOTHING_HELD):
        return Withdrawal.WITHDRAWN
    if begun.outcome == UnlinkStart.ALREADY_UNLINKED:
        return Withdrawal.PENDING
    if begun.link_id is None or begun.credential is None:
        raise RuntimeError("an unlink began without its link")
    try:
        credential = open_credential(sealer, owner_subject, begun.credential)
    except SealBroken:
        logger.warning("an unlinked token does not open with the key in use; it is deleted")
        store.end_unlink(owner_subject, begun.link_id)
        return Withdrawal.REMOVE_BY_HAND
    try:
        provider.revoke(credential)
    except GrantRefused:
        pass
    except ProviderUnavailable as unavailable:
        if unavailable.retry_after is not None:
            asked = retry_wait(1, timedelta(seconds=unavailable.retry_after))
            store.postpone_revocation(owner_subject, begun.link_id, now + asked)
        logger.info("a revocation was not confirmed; the worker retries it")
        return Withdrawal.PENDING
    store.end_unlink(owner_subject, begun.link_id)
    logger.info("calendar link removed")
    return Withdrawal.WITHDRAWN
