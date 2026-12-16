"""EKO-2-02 K-06 leg 3 (ADR-0003 *Account lifecycle*: "no application endpoint creates an
account"): the composed application's OpenAPI document exposes no account-creating operation,
and no file under `backend/app/` reaches Keycloak's admin REST surface (`admin/realms`).

A 401 walk alone cannot see an account-creating route kept behind a session that calls the
admin API; these two checks can, and each is shown failing on a planted counterpart.
"""

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from tests.support.api_surface import real_app

APP_ROOT = Path(__file__).resolve().parents[2] / "app"
# Words an operation creating or registering an account would carry in its path or identifier.
ACCOUNT_WORDS = re.compile(
    r"regist|sign-?up|enrol|user|account|member|staff|invit|admin|role", re.IGNORECASE
)
ADMIN_API = re.compile(r"admin/realms", re.IGNORECASE)
CHANGING = ("post", "put", "patch", "delete")


def account_operations(document: dict[str, Any]) -> list[str]:
    found = []
    for path, item in document.get("paths", {}).items():
        for method, operation in item.items():
            named = f"{path} {operation.get('operationId', '')}"
            if ACCOUNT_WORDS.search(named):
                found.append(f"{method.upper()} {path}")
    return found


def admin_api_references(files: dict[str, str]) -> list[str]:
    return sorted(name for name, text in files.items() if ADMIN_API.search(text))


def application_sources() -> dict[str, str]:
    return {
        str(p.relative_to(APP_ROOT)): p.read_text(encoding="utf-8")
        for p in APP_ROOT.rglob("*")
        if p.is_file() and p.suffix != ".pyc"
    }


def test_k06_openapi_document_exposes_no_account_operation() -> None:
    document = real_app().openapi()
    assert document["paths"], "an empty document would pass vacuously"
    assert account_operations(document) == []


def test_k06_the_only_changing_operations_are_logout_and_customer_create() -> None:
    document = real_app().openapi()
    changing = {
        f"{method.upper()} {path}"
        for path, item in document["paths"].items()
        for method in item
        if method in CHANGING
    }
    # EKO-3-01 adds customer creation (decision H6-B A on Issue #195); it creates no account.
    # EKO-3-05 adds customer edit, archive and restore (Q-5 on Issue #253); EKO-4-01 visit
    # planning (Issue #268), which creates no account; EKO-4-02 visit edit, reschedule and cancel
    # (Issue #279), which change no account; EKO-4-03 note create on a visit and on a customer and
    # note edit (Issue #296), which change no account; EKO-4-04 action create, edit and status
    # change (Issue #312), which change no account; EKO-3-07 the manager's reassignment of
    # customers (Issue #318), which changes no account; EKO-5-01 calendar link start, completion
    # and unlink (Issue #328), which create, alter and authenticate no account (ADR-0006 *Who
    # links*); EKO-5-03 the page-open read of the caller's own calendar (Issue #377), which
    # changes no account; EKO-5-04 the owner's reschedule and cancel decisions (Issue #378), which
    # change no account.
    assert changing == {
        "POST /api/auth/logout",
        "POST /api/customers",
        "PUT /api/customers/{customer_id}",
        "POST /api/customers/{customer_id}/archive",
        "POST /api/customers/{customer_id}/restore",
        "POST /api/visits",
        "PUT /api/visits/{visit_id}",
        "POST /api/visits/{visit_id}/reschedule",
        "POST /api/visits/{visit_id}/cancel",
        "POST /api/visits/{visit_id}/decision/reschedule",
        "POST /api/visits/{visit_id}/decision/cancel",
        "POST /api/visits/{visit_id}/notes",
        "POST /api/customers/{customer_id}/notes",
        "PUT /api/notes/{note_id}",
        "POST /api/actions",
        "PUT /api/actions/{action_id}",
        "POST /api/actions/{action_id}/status",
        "POST /api/customers/reassign",
        "POST /api/calendar-link/start",
        "POST /api/calendar-link/complete",
        "DELETE /api/calendar-link",
        "POST /api/calendar-link/read",
    }


def test_k06_no_application_source_calls_keycloak_admin_api() -> None:
    sources = application_sources()
    assert "auth/oidc.py" in {name.replace("\\", "/") for name in sources}
    assert admin_api_references(sources) == []


@pytest.mark.parametrize(
    "path, operation_id",
    [
        ("/api/auth/register", "register"),
        ("/api/users", "create_user"),
        ("/api/staff/{subject}", "staff_create"),
        ("/api/eko/x", "signup"),
        ("/api/accounts", "create"),
    ],
)
def test_k06_contrast_a_planted_account_operation_is_found(path: str, operation_id: str) -> None:
    app: FastAPI = real_app()

    @app.post(path, operation_id=operation_id)
    def planted() -> dict[str, bool]:
        return {"created": True}

    assert account_operations(app.openapi()) != []


@pytest.mark.parametrize(
    "text",
    [
        'URL = f"{base}/admin/realms/eko/users"\n',
        'client.post("https://auth.invalid/ADMIN/REALMS/eko/users")\n',
    ],
)
def test_k06_contrast_a_planted_admin_api_call_is_found(text: str) -> None:
    assert admin_api_references({"services/accounts.py": text}) == ["services/accounts.py"]
