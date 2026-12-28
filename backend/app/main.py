"""Application factory: `uvicorn app.main:create_app --factory`.

The request half of ADR-0005's addendum of 2026-11-02 lives here, where ADR-0001 places error
handling: `install_request_handling` puts one ASGI layer outside Starlette's server-error
middleware. It binds a correlation identifier per request, adds `Eko-Correlation-Id` to every
response and `Cache-Control: no-store` under `/api/`, writes the request line, and writes the
error line of an unhandled exception once, as its type and location only.
"""

import json
import logging
import re
import secrets
import time
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Request, Response, routing
from fastapi.exception_handlers import (
    http_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.actions import LARGEST_ACTION_BODY, TRANSITION_REFUSED
from app.api.actions import router as actions_router
from app.api.auth import router as auth_router
from app.api.calendar_link import router as calendar_link_router
from app.api.customers import LARGEST_CREATE_BODY, NIP_TAKEN, NipTakenProblem
from app.api.customers import router as customers_router
from app.api.health import router as health_router
from app.api.notes import LARGEST_NOTE_BODY
from app.api.notes import router as notes_router
from app.api.reference import router as reference_router
from app.api.reps import router as reps_router
from app.api.visits import LARGEST_VISIT_BODY
from app.api.visits import router as visits_router
from app.auth.crypto import Sealer, derive_key
from app.auth.gate import (
    AccessFirstRoute,
    OriginRefused,
    RoleRefused,
    authenticate,
    routes_without_access_first,
)
from app.auth.oidc import OidcClient, http_client
from app.auth.sessions import Authenticator, Unauthenticated, Unavailable
from app.core.clock import SystemClock
from app.core.logs import RequestLine, correlation_id, install_interpreter_hooks
from app.core.settings import AuthSettings, CalendarSettings, Settings, load_settings
from app.data.calendar_events import CalendarQueue
from app.data.database import Database
from app.data.sessions import SessionStore, StorageUnavailable
from app.domain.actions import ActionNotFound, TransitionRefused
from app.domain.calendar_link import LinkRefused, ProviderDown, TryLater
from app.domain.customers import CustomerArchived, CustomerNotFound, NipTaken, TargetRefused
from app.domain.notes import NoteNotFound
from app.domain.ownership import NotPermitted
from app.domain.visits import NotAwaitingDecision, VisitCancelled, VisitHeld, VisitNotFound
from app.integrations.google import GoogleCalendarProvider
from app.integrations.google import http_client as calendar_http_client

logger = logging.getLogger(__name__)

# The access dependency's exemption list (ADR-0003 addendum of 2026-10-28): exactly these three.
# Adding a path here is a change to ADR-0003, recorded as an addendum.
PUBLIC_PATHS = frozenset({"/api/auth/login", "/api/auth/callback", "/api/health"})
# The ADR-0003 roles addendum of EKO-2-02 (accepted 2026-11-16): operations a caller with no
# application role may still call, and operations that read or change no CRM data. Every other
# operation, one registered later included, is CRM class. Adding an entry is a gate-1 decision.
ROLE_FREE_OPERATIONS = frozenset({("POST", "/api/auth/logout")})
NON_CRM_OPERATIONS = frozenset({("GET", "/api/auth/session"), ("POST", "/api/auth/logout")})

STANDARD_METHODS = frozenset(
    {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"}
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
ROUTE_LIMIT = 256
CORRELATION_HEADER = b"eko-correlation-id"
# The most bytes an `/api/` request body may carry (fix round 1, R-01 A): the largest create body
# whose fields pass their raw caps is `LARGEST_CREATE_BODY` (1 842 656 bytes), rounded up to
# 2 MiB; `create_app()` refuses to build if a body route ever needs more (the visit create
# since EKO-4-01, `LARGEST_VISIT_BODY`; the note body since EKO-4-03, `LARGEST_NOTE_BODY`; the
# action body since EKO-4-04, `LARGEST_ACTION_BODY`).
REQUEST_BODY_LIMIT = 2 * 1024 * 1024
BODY_TOO_LARGE = "request body too large"
# A 422 names at most this many errors, each string in it at most this long: one per unknown key
# would otherwise grow with the body (fix round 2, decision D).
_ERROR_COUNT_LIMIT = 50
_ERROR_TEXT_LIMIT = 200
SERVER_ERROR_BODY = b"Internal Server Error"
# The single-page application's route the calendar provider redirects the browser to (ADR-0006
# *Binding to the rep's own session*, step 2); the backend serves no callback of its own.
CALENDAR_LINK_CALLBACK = "/google-link/callback"
LINK_REFUSED = "link refused"
TRY_LATER = "try again later"


def _is_api(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def opaque_route(path: str, fixed_segments: frozenset[str]) -> str:
    """An unmatched path with every segment that is not a fixed route segment or a lower-case
    UUID written `*`, so no value a client put in the path is written."""
    segments = path.split("/")
    kept = [s if s == "" or s in fixed_segments or UUID.fullmatch(s) else "*" for s in segments]
    return "/".join(kept)[:ROUTE_LIMIT]


def limited_receive(receive: Receive, scope: Scope) -> Receive:
    """`receive`, refusing with 413 once the body passes `REQUEST_BODY_LIMIT`: a stated
    `Content-Length` before any byte is read, and the bytes counted as they arrive, so a body
    without a length is cut off too. Nothing reads the body before the access decision
    (`AccessFirstRoute`), so a refused caller gets the access answer instead (ADR-0003-C34)."""
    stated = [
        value for name, value in scope.get("headers", []) if name.lower() == b"content-length"
    ]
    declared = max((int(v) for v in stated if v.strip().isdigit()), default=0)
    received = 0

    async def limited() -> Message:
        nonlocal received
        if declared > REQUEST_BODY_LIMIT:
            raise HTTPException(413, BODY_TOO_LARGE)
        message = await receive()
        if message["type"] == "http.request":
            received += len(message.get("body", b""))
            if received > REQUEST_BODY_LIMIT:
                raise HTTPException(413, BODY_TOO_LARGE)
        return message

    return limited


class RequestHandling:
    """The outermost layer: outside Starlette's server-error middleware, so it also shapes the
    500 that middleware sends and the router's own 404, 405 and redirects."""

    def __init__(self, app: ASGIApp, served: FastAPI) -> None:
        self.app = app
        self.served = served

    def _route(self, scope: Scope) -> str:
        # Read from the routes as served: an included router is one entry of `app.routes`, and
        # the matched route's own path lacks the router's prefix.
        contexts = list(routing.iter_route_contexts(self.served.routes))
        matched = scope.get("route")
        for context in contexts:
            if matched is not None and context.route is matched:
                return (context.path or "")[:ROUTE_LIMIT]
        fixed = frozenset(
            segment
            for context in contexts
            for segment in (context.path or "").split("/")
            if segment and "{" not in segment
        )
        return opaque_route(str(scope.get("path", "")), fixed)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        identifier = secrets.token_hex(16)
        bound = correlation_id.set(identifier)
        started = time.perf_counter_ns()
        api = _is_api(str(scope.get("path", "")))
        status: int | None = None

        async def shaped(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                dropped = {CORRELATION_HEADER, b"cache-control"} if api else {CORRELATION_HEADER}
                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() not in dropped
                ]
                headers.append((CORRELATION_HEADER, identifier.encode("ascii")))
                if api:
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, limited_receive(receive, scope) if api else receive, shaped)
        except Exception:
            # Written once, here; the exception is not passed on, so uvicorn writes no second one.
            logger.error("unhandled exception in a request", exc_info=True)
            if status is None:
                await shaped(
                    {
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [
                            (b"content-type", b"text/plain; charset=utf-8"),
                            (b"content-length", str(len(SERVER_ERROR_BODY)).encode("ascii")),
                        ],
                    }
                )
                await shaped({"type": "http.response.body", "body": SERVER_ERROR_BODY})
        finally:
            method = str(scope.get("method", ""))
            line = RequestLine(
                method=method if method in STANDARD_METHODS else "OTHER",
                route=self._route(scope),
                status=500 if status is None else status,
                duration_ms=round((time.perf_counter_ns() - started) / 1_000_000, 3),
                correlation_id=identifier,
            )
            logger.info("request", extra={"eko_request": line})
            correlation_id.reset(bound)


class _EscapedJSONResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return json.dumps(content, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _bounded(value: object) -> str | int | float | bool:
    if isinstance(value, bool | int | float):
        return value
    return str(value)[:_ERROR_TEXT_LIMIT]


def _public_error(error: Mapping[str, Any]) -> dict[str, Any]:
    """`loc`, `msg`, `type` and a scalar `ctx` only: never `input`, so neither a value the caller
    sent nor the body is echoed or walked (fix round 2, decision D). Every string is bounded,
    since a `loc` can hold an unknown key the caller chose."""
    public: dict[str, Any] = {
        "type": _bounded(error.get("type", "")),
        "loc": [item if isinstance(item, int) else _bounded(item) for item in error.get("loc", ())],
        "msg": _bounded(error.get("msg", "")),
    }
    context = error.get("ctx")
    if isinstance(context, Mapping):
        public["ctx"] = {_bounded(k): _bounded(v) for k, v in context.items()}
    return public


async def _rejected_request(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, RequestValidationError):
        raise exc
    errors = [_public_error(error) for error in exc.errors()[:_ERROR_COUNT_LIMIT]]
    try:
        return JSONResponse({"detail": errors}, status_code=422)
    except UnicodeEncodeError:
        # A guard against a library change, not reachable through the current models (a key with
        # a lone surrogate is one `string_unicode` at the body): a lone surrogate has no UTF-8
        # form, so the same body, escaped, instead of a 500.
        return _EscapedJSONResponse({"detail": errors}, status_code=422)


async def _http_error(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, HTTPException):
        raise exc
    return await http_exception_handler(request, exc)


def install_request_handling(app: FastAPI) -> None:
    """The one entry for the request half; `create_app()` and every fixture app call it."""
    if app.middleware_stack is not None:
        raise RuntimeError("request handling must be installed before the first request")
    # FastAPI's own handlers, named so a fixture app gets the same ones: none writes a message
    # or the rejected input to a log.
    app.add_exception_handler(RequestValidationError, _rejected_request)
    app.add_exception_handler(HTTPException, _http_error)
    inner = app.build_middleware_stack

    def build() -> ASGIApp:
        return RequestHandling(inner(), app)

    # The only hook outside Starlette's ServerErrorMiddleware, which build_middleware_stack puts
    # outermost; a user middleware would sit inside it and miss its 500.
    app.build_middleware_stack = build  # type: ignore[method-assign]


def _problem(status: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


async def _unauthenticated(request: Request, exc: Exception) -> Response:
    return _problem(401, "not authenticated")


async def _origin_refused(request: Request, exc: Exception) -> Response:
    return _problem(403, "origin refused")


async def _role_refused(request: Request, exc: Exception) -> Response:
    return _problem(403, "not permitted")


async def _unavailable(request: Request, exc: Exception) -> Response:
    return _problem(503, "temporarily unavailable")


async def _not_found(request: Request, exc: Exception) -> Response:
    # One answer for a record that exists nowhere and one outside the caller's scope
    # (ADR-0003 addendum of EKO-3-01, section 3): nothing about the record is in it.
    return _problem(404, "not found")


async def _restore_first(request: Request, exc: Exception) -> Response:
    # Only a customer inside the caller's scope reaches this (EKO-3-05 G-4 A, D-2 S-2 A), its own
    # records' for a visit create (EKO-4-01 G-1 A, ADR-0003-C42).
    return _problem(409, "restore it first")


async def _visit_held(request: Request, exc: Exception) -> Response:
    # Only the caller's own visit reaches this (ADR-0003-C44): it can only be cancelled (G-1 A).
    return _problem(409, "visit held")


async def _visit_cancelled(request: Request, exc: Exception) -> Response:
    # Only the caller's own visit reaches this (ADR-0003-C44): Cancelled is final (G-3 A).
    return _problem(409, "visit cancelled")


async def _not_awaiting_decision(request: Request, exc: Exception) -> Response:
    # Only the caller's own visit reaches this (ADR-0003-C44); one detail for every state that is
    # not Awaiting decision, so the SPA reads the visit again to tell them apart (Q-A6 A).
    return _problem(409, "not awaiting decision")


async def _transition_refused(request: Request, exc: Exception) -> Response:
    # Only an action inside the caller's scope whose target the caller may set reaches this
    # (ADR-0003-C48, Q-C A); the detail names no status.
    return _problem(409, TRANSITION_REFUSED)


# EKO-3-07 (K-04): one detail for every refused reassignment target; it names no subject.
TARGET_REFUSED = "target not accepted"


async def _target_refused(request: Request, exc: Exception) -> Response:
    # Judged after the body and before any customer (the EKO-3-07 addendum's answer order).
    return _problem(409, TARGET_REFUSED)


async def _link_refused(request: Request, exc: Exception) -> Response:
    # One answer for every refused completion: which check failed is not said (ADR-0006-C1).
    return _problem(409, LINK_REFUSED)


async def _try_later(request: Request, exc: Exception) -> Response:
    # Only the caller's own unlinked link reaches this (Q-A3 A): no token, no provider message.
    return _problem(409, TRY_LATER)


async def _nip_taken(request: Request, exc: Exception) -> Response:
    # The reference is set only by the service, for an all-records caller (ADR-0003-C38).
    existing = exc.existing if isinstance(exc, NipTaken) else None
    answer = NipTakenProblem(detail=NIP_TAKEN, existing_customer_id=existing)
    return JSONResponse(answer.body(), status_code=409)


def _check_access_first(app: FastAPI) -> None:
    if routes_without_access_first(app):
        raise RuntimeError("a route would read its body before the access decision")


class AccessFirstApp(FastAPI):
    """The application: every route, one registered later included, is an `AccessFirstRoute`
    (ADR-0003-C34). It is the router's route class, and the middleware stack, built before the
    first request, is refused while any served route is of another class, so a router created
    without it is never served."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.router.route_class = AccessFirstRoute

    def build_middleware_stack(self) -> ASGIApp:
        _check_access_first(self)
        return super().build_middleware_stack()


def _public_routes(app: FastAPI) -> tuple[object, ...]:
    """The served route objects of `PUBLIC_PATHS`; building fails unless each path is found."""
    found = [c for c in routing.iter_route_contexts(app.routes) if c.path in PUBLIC_PATHS]
    if {c.path for c in found} != PUBLIC_PATHS:
        raise RuntimeError("a public route is not served")
    return tuple(c.route for c in found)


def _listed_routes(app: FastAPI, operations: frozenset[tuple[str, str]]) -> tuple[object, ...]:
    """The served route objects of `operations`; building fails unless each (method, path) is
    served, and unless every method a resolved route object serves is listed, since the gate
    matches the object."""
    found: dict[int, object] = {}
    served: set[tuple[str, str]] = set()
    for context in routing.iter_route_contexts(app.routes):
        methods = {(m, context.path or "") for m in getattr(context.route, "methods", None) or ()}
        if methods & operations:
            if not methods <= operations:
                raise RuntimeError("a listed route serves a method that is not listed")
            found[id(context.route)] = context.route
            served |= methods
    if served != operations:
        raise RuntimeError("a listed operation is not served")
    return tuple(found.values())


def _check_lists() -> None:
    listed = ROLE_FREE_OPERATIONS | NON_CRM_OPERATIONS
    if any(path in PUBLIC_PATHS for _, path in listed):
        raise RuntimeError("a listed operation is served without a session")
    if not ROLE_FREE_OPERATIONS <= NON_CRM_OPERATIONS:
        raise RuntimeError("a role-free operation is not in the non-CRM list")


def create_app() -> FastAPI:
    # Uvicorn's worker processes are fresh interpreters that apply only `log_config`; this is the
    # one place a serving process gets the hooks (ADR-0005 amendment at verification, R-01).
    install_interpreter_hooks()
    try:
        settings = load_settings(Settings)
        auth_settings = load_settings(AuthSettings)
        calendar_settings = load_settings(CalendarSettings)
        database = Database.from_settings(settings)
        clock = SystemClock()
        http = http_client()
        calendar_http = calendar_http_client()
        # The one composition of the calendar provider in `backend` (ADR-0006-C28): the
        # configured name is `google`, the only value the settings accept.
        calendar_provider = GoogleCalendarProvider.from_settings(
            calendar_settings,
            calendar_http,
            redirect_uri=f"{auth_settings.app_origin}{CALENDAR_LINK_CALLBACK}",
        )
        auth = Authenticator(
            origin=auth_settings.app_origin,
            store=SessionStore(database),
            oidc=OidcClient(auth_settings, http),
            sealer=Sealer(auth_settings.session_key()),
            clock=clock,
            address_key=derive_key(auth_settings.session_key(), "login-start client address"),
        )

        @asynccontextmanager
        async def lifespan(_: FastAPI) -> AsyncIterator[None]:
            yield
            http.close()
            calendar_http.close()
            database.dispose()

        # The OpenAPI document and docs stay outside /api/: proxy forwards only /api/ to backend,
        # so they are reachable only inside the composition network (ADR-0003-C23).
        app = AccessFirstApp(
            title="Eko_CRM API",
            openapi_url="/openapi.json",
            docs_url="/docs",
            redoc_url="/redoc",
            lifespan=lifespan,
            # Every route, one registered later included, passes the access dependency.
            dependencies=[Depends(authenticate)],
        )
        app.state.database = database
        app.state.clock = clock
        app.state.auth = auth
        app.state.calendar_provider = calendar_provider
        app.state.calendar_sealer = Sealer(calendar_settings.token_key())
        app.state.calendar_queue = CalendarQueue(calendar_settings.app_calendar_environment_id)
        app.include_router(health_router, prefix="/api")
        app.include_router(auth_router, prefix="/api")
        app.include_router(customers_router, prefix="/api")
        app.include_router(reference_router, prefix="/api")
        app.include_router(reps_router, prefix="/api")
        app.include_router(visits_router, prefix="/api")
        app.include_router(notes_router, prefix="/api")
        app.include_router(actions_router, prefix="/api")
        app.include_router(calendar_link_router, prefix="/api")
        _check_access_first(app)
        if LARGEST_CREATE_BODY > REQUEST_BODY_LIMIT:
            raise RuntimeError("the request body limit refuses a valid customer")
        if LARGEST_VISIT_BODY > REQUEST_BODY_LIMIT:
            raise RuntimeError("the request body limit refuses a valid visit")
        if LARGEST_NOTE_BODY > REQUEST_BODY_LIMIT:
            raise RuntimeError("the request body limit refuses a valid note")
        if LARGEST_ACTION_BODY > REQUEST_BODY_LIMIT:
            raise RuntimeError("the request body limit refuses a valid action")
        auth.public_routes = _public_routes(app)
        _check_lists()
        app.state.role_free_routes = _listed_routes(app, ROLE_FREE_OPERATIONS)
        app.state.non_crm_routes = _listed_routes(app, NON_CRM_OPERATIONS)
        app.add_exception_handler(Unauthenticated, _unauthenticated)
        app.add_exception_handler(OriginRefused, _origin_refused)
        app.add_exception_handler(RoleRefused, _role_refused)
        app.add_exception_handler(Unavailable, _unavailable)
        app.add_exception_handler(StorageUnavailable, _unavailable)
        app.add_exception_handler(NotPermitted, _role_refused)
        app.add_exception_handler(CustomerNotFound, _not_found)
        app.add_exception_handler(VisitNotFound, _not_found)
        app.add_exception_handler(NoteNotFound, _not_found)
        app.add_exception_handler(ActionNotFound, _not_found)
        app.add_exception_handler(CustomerArchived, _restore_first)
        app.add_exception_handler(VisitHeld, _visit_held)
        app.add_exception_handler(VisitCancelled, _visit_cancelled)
        app.add_exception_handler(NotAwaitingDecision, _not_awaiting_decision)
        app.add_exception_handler(TransitionRefused, _transition_refused)
        app.add_exception_handler(NipTaken, _nip_taken)
        app.add_exception_handler(TargetRefused, _target_refused)
        app.add_exception_handler(LinkRefused, _link_refused)
        app.add_exception_handler(TryLater, _try_later)
        app.add_exception_handler(ProviderDown, _unavailable)
        install_request_handling(app)
        return app
    except Exception:
        # Uvicorn catches only a TypeError from the factory; anything else would reach
        # multiprocessing's traceback print with its message (ADR-0005 amendment, S-2).
        logger.error("the application could not be built", exc_info=True)
        raise SystemExit(1) from None
