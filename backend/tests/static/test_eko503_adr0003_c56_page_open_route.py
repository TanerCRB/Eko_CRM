"""EKO-5-03, ADR-0003-C56 (the addendum draft, sections 6 and 9; Q-A3 A), static half: the page-open
route is one `POST`, uses the access-first route class, requires `rep` through the shared
link-owner dependency, takes the owner from the session only (its body and query declare no
field), and no other route reaches the service that queues the read. A planted route without the
`rep` requirement, or one taking an owner in its body, fails the check. The runtime half (403, 422,
the 30-second limit) is `tests/runtime/eko503/test_eko503_k06_timing_and_the_page_open_read.py`.
"""

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, FastAPI, routing
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict

from app.api import calendar_link
from app.auth.gate import AccessFirstRoute
from tests.support.api_surface import real_app

PATH = "/api/calendar-link/read"


def dependants(dependant: Dependant) -> Iterator[Dependant]:
    yield dependant
    for child in dependant.dependencies:
        yield from dependants(child)


def declared_fields(dependant: Dependant) -> list[str]:
    """Every field the route's body and query models declare."""
    found: list[str] = []
    for param in [*dependant.body_params, *dependant.query_params]:
        annotation: Any = param.field_info.annotation
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            found += list(annotation.model_fields)
        else:
            found.append(param.name)
    return found


def served(app: FastAPI) -> list[tuple[str, APIRoute]]:
    """Every API route as served, with its full path."""
    return [
        (context.path or "", context.route)
        for context in routing.iter_route_contexts(app.routes)
        if isinstance(context.route, APIRoute)
    ]


def page_open_problems(app: FastAPI) -> list[str]:
    routes = [route for path, route in served(app) if path == PATH]
    problems: list[str] = []
    if [sorted(r.methods or ()) for r in routes] != [["POST"]]:
        problems.append("not exactly one POST route")
    for route in routes:
        if not isinstance(route, AccessFirstRoute):
            problems.append("not the access-first route class")
        calls = {d.call for d in dependants(route.dependant)}
        if calendar_link.link_owner not in calls:
            problems.append("no rep requirement")
        fields = [f for d in dependants(route.dependant) for f in declared_fields(d)]
        if fields:
            problems.append(f"declares {sorted(fields)}")
    others = [
        path
        for path, route in served(app)
        if path != PATH and route.endpoint is calendar_link.request_read
    ]
    if others:
        problems.append(f"reached by {others}")
    return problems


def test_eko503_c56_the_page_open_route_needs_rep_and_names_nothing() -> None:
    assert page_open_problems(real_app()) == []


class Named(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner: str


class Out(BaseModel):
    started: bool


def planted(*, with_rep: bool, named: bool) -> FastAPI:
    """A bare application holding one planted page-open route."""
    app = FastAPI()
    router = APIRouter(route_class=AccessFirstRoute)
    if named:

        @router.post(PATH)
        def read_named(owner: calendar_link.Owner, body: Named) -> Out:
            return Out(started=False)

    elif with_rep:

        @router.post(PATH)
        def read_with_rep(owner: calendar_link.Owner, body: calendar_link.CalendarReadIn) -> Out:
            return Out(started=False)

    else:

        @router.post(PATH)
        def read_without_rep(body: calendar_link.CalendarReadIn) -> Out:
            return Out(started=False)

    app.include_router(router)
    return app


def test_eko503_c56_contrast_a_planted_route_without_rep_fails() -> None:
    assert page_open_problems(planted(with_rep=False, named=False)) == ["no rep requirement"]


def test_eko503_c56_contrast_a_planted_route_taking_an_owner_fails() -> None:
    assert page_open_problems(planted(with_rep=True, named=True)) == ["declares ['owner']"]


def test_eko503_c56_contrast_the_planted_route_with_rep_and_no_field_passes() -> None:
    assert page_open_problems(planted(with_rep=True, named=False)) == []
