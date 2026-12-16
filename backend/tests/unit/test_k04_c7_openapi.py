"""K-04: ADR-0001-C7 (valid OpenAPI 3.x) and the backend side of ADR-0003-C23."""

from typing import Any

from fastapi.testclient import TestClient

from tests.support.openapi import openapi_3_errors

SWAGGER_2: dict[str, Any] = {
    "swagger": "2.0",
    "info": {"title": "x", "version": "1"},
    "paths": {},
}


def test_k04_c7_openapi_document_is_valid_3x(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert openapi_3_errors(response.json()) == []


def test_k04_c7_check_rejects_an_openapi_2_document() -> None:
    assert openapi_3_errors(SWAGGER_2) != []


def test_k04_c7_check_rejects_a_3x_document_that_does_not_validate() -> None:
    assert openapi_3_errors({"openapi": "3.1.0", "paths": {}}) != []


def test_k04_c23_openapi_and_docs_are_not_served_under_the_api_prefix(client: TestClient) -> None:
    # proxy forwards only /api/ to backend, so nothing under it may describe the API.
    for path in ("/api/openapi.json", "/api/docs", "/api/redoc", "/api/docs/oauth2-redirect"):
        assert client.get(path).status_code == 404, path


def test_k04_c23_api_prefix_holds_exactly_health_the_four_auth_routes_and_customers(
    client: TestClient,
) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert sorted(paths) == [
        "/api/actions",
        "/api/actions/{action_id}",
        "/api/actions/{action_id}/history",
        "/api/actions/{action_id}/status",
        "/api/auth/callback",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/session",
        "/api/calendar-link",
        "/api/calendar-link/complete",
        "/api/calendar-link/read",
        "/api/calendar-link/start",
        "/api/customers",
        "/api/customers/reassign",
        "/api/customers/{customer_id}",
        "/api/customers/{customer_id}/actions",
        "/api/customers/{customer_id}/archive",
        "/api/customers/{customer_id}/notes",
        "/api/customers/{customer_id}/restore",
        "/api/health",
        "/api/notes/{note_id}",
        "/api/notes/{note_id}/actions",
        "/api/reference/voivodeships",
        "/api/reminders",
        "/api/reps",
        "/api/visits",
        "/api/visits/awaiting-decision",
        "/api/visits/period",
        "/api/visits/{visit_id}",
        "/api/visits/{visit_id}/cancel",
        "/api/visits/{visit_id}/decision/cancel",
        "/api/visits/{visit_id}/decision/reschedule",
        "/api/visits/{visit_id}/notes",
        "/api/visits/{visit_id}/reschedule",
    ]
    # EKO-3-01 (decision H6-B A on Issue #195): the three customer operations; EKO-3-05 (Q-5 on
    # Issue #253) adds edit, archive and restore.
    assert sorted(paths["/api/customers"]) == ["get", "post"]
    assert sorted(paths["/api/customers/{customer_id}"]) == ["get", "put"]
    assert sorted(paths["/api/health"]) == ["get", "head"]
    # EKO-3-02 (Q-3 A on Issue #208): the read-only voivodeship and county reference.
    assert sorted(paths["/api/reference/voivodeships"]) == ["get"]
    # EKO-3-08 (G-4 A on Issue #216): the manager's list of reps.
    assert sorted(paths["/api/reps"]) == ["get"]
    # EKO-3-07 (Issue #318): the manager's reassignment of customers.
    assert sorted(paths["/api/customers/reassign"]) == ["post"]
    # EKO-4-01 (Issue #268): plan a visit, read it, list all and a period.
    assert sorted(paths["/api/visits"]) == ["get", "post"]
    assert sorted(paths["/api/visits/period"]) == ["get"]
    # EKO-4-02 (A-5 A, A-6 on Issue #279): edit it, reschedule it, cancel it; no delete.
    assert sorted(paths["/api/visits/{visit_id}"]) == ["get", "put"]
    assert sorted(paths["/api/visits/{visit_id}/reschedule"]) == ["post"]
    assert sorted(paths["/api/visits/{visit_id}/cancel"]) == ["post"]
    # EKO-5-04 (Q-A1 A, Q-A3 A on Issue #378): the owner's prompt read and its two decisions.
    assert sorted(paths["/api/visits/awaiting-decision"]) == ["get"]
    assert sorted(paths["/api/visits/{visit_id}/decision/reschedule"]) == ["post"]
    assert sorted(paths["/api/visits/{visit_id}/decision/cancel"]) == ["post"]
    # EKO-4-03 (Issue #296): add and list a visit's and a customer's notes, edit a note; no delete.
    assert sorted(paths["/api/visits/{visit_id}/notes"]) == ["get", "post"]
    assert sorted(paths["/api/customers/{customer_id}/notes"]) == ["get", "post"]
    assert sorted(paths["/api/notes/{note_id}"]) == ["put"]
    # EKO-4-04 (Issue #312): create and list actions, read, edit, change the status of and read the
    # history of one, list a note's and a customer's; no delete.
    assert sorted(paths["/api/actions"]) == ["get", "post"]
    assert sorted(paths["/api/actions/{action_id}"]) == ["get", "put"]
    assert sorted(paths["/api/actions/{action_id}/status"]) == ["post"]
    assert sorted(paths["/api/actions/{action_id}/history"]) == ["get"]
    assert sorted(paths["/api/notes/{note_id}/actions"]) == ["get"]
    assert sorted(paths["/api/customers/{customer_id}/actions"]) == ["get"]
    # EKO-4-05 (Issue #313): the caller's reminders, a read only.
    assert sorted(paths["/api/reminders"]) == ["get"]
    # EKO-5-01 (Issue #328): start and complete a link, read its status, unlink it.
    assert sorted(paths["/api/calendar-link"]) == ["delete", "get"]
    assert sorted(paths["/api/calendar-link/start"]) == ["post"]
    assert sorted(paths["/api/calendar-link/complete"]) == ["post"]
    # EKO-5-03 (Q-A3 A on Issue #377): the page-open read of the caller's own calendar.
    assert sorted(paths["/api/calendar-link/read"]) == ["post"]
