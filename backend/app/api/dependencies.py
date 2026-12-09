"""Request-scoped dependencies shared by the API's routers."""

from fastapi import Request

from app.core.clock import Clock
from app.data.calendar_events import CalendarQueue
from app.data.database import Database


def get_database(request: Request) -> Database:
    database: Database = request.app.state.database
    return database


def get_calendar_queue(request: Request) -> CalendarQueue:
    """The calendar queue of this environment (EKO-5-02), set by `create_app()`."""
    queue: CalendarQueue = request.app.state.calendar_queue
    return queue


def get_clock(request: Request) -> Clock:
    """The application's one clock (ADR-0002-C13), set by `create_app()`; a test sets its own."""
    clock: Clock = request.app.state.clock
    return clock
