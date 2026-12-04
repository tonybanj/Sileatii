"""Django layers: host routing, middleware context, scoped managers, services + audit, outbox."""

import uuid
from decimal import Decimal

import pytest
from django.conf import settings
from django.test import Client

from apps.audit.services import verify_chain
from apps.core import outbox
from apps.core.db import system_session, tenant_session
from apps.core.errors import ContextError
from apps.tenancy import services
from apps.tenancy.middleware import tenant_slug_from_host
from apps.tenancy.models import School
from tests.factories import make_session


def client_for(w, token=None):
    c = Client(HTTP_HOST=f"{w.tenant['slug']}.{settings.BASE_DOMAIN}")
    if token is not None:
        c.cookies[settings.EDU_SESSION_COOKIE] = token
    return c


@pytest.mark.parametrize(
    "host, slug",
    [
        ("greenfield.sileatii.test", "greenfield"),
        ("GREENFIELD.sileatii.test:8000", "greenfield"),
        ("sileatii.test", None),
        ("admin.sileatii.test", None),
        ("a.b.sileatii.test", None),
        ("greenfield.evil.test", None),
    ],
)
def test_host_routing(host, slug):
    assert tenant_slug_from_host(host) == slug


def test_signed_in_request_sees_only_its_school(world):
    a, b = world(), world()
    body = client_for(a, a.token).get("/api/v1/context").json()
    assert body["tenant_id"] == str(a.tenant_id)
    assert body["schools"] == [a.school["name"]]
    assert b.school["name"] not in body["schools"] or a.school["name"] == b.school["name"]


def test_session_from_another_school_is_refused(world):
    a, b = world(), world()
    resp = client_for(b, a.token).get("/api/v1/context")
    assert resp.status_code == 403
    assert resp.json()["error"] == "LT003"


def test_unknown_school_is_404(world):
    world()
    resp = Client(HTTP_HOST=f"no-such-school.{settings.BASE_DOMAIN}").get("/api/v1/context")
    assert resp.status_code == 404


def test_pending_mfa_session_is_401(world):
    w = world()
    resp = client_for(w, make_session(w.user_id, stage="pending_mfa")).get("/api/v1/context")
    assert resp.status_code == 401
    assert resp.json()["error"] == "LT005"


def test_anonymous_on_tenant_host_gets_no_data(world):
    w = world()
    resp = client_for(w).get("/api/v1/context")
    assert resp.status_code == 401


def test_health_needs_no_tenant():
    assert Client(HTTP_HOST=settings.BASE_DOMAIN).get("/healthz").json() == {"status": "ok"}


def test_scoped_manager_fails_closed_without_context():
    with pytest.raises(ContextError) as exc:
        list(School.objects.all())
    assert exc.value.code == "LT001"


def test_scoped_manager_refuses_creating_for_another_tenant(world):
    a = world()
    with tenant_session(a.token, a.tenant_id), pytest.raises(ContextError) as exc:
        School.objects.create(tenant_id=uuid.uuid4(), name="X", school_type="day")
    assert exc.value.code == "LT003"


def test_service_writes_are_audited_and_chain_verifies(world):
    w = world()
    with tenant_session(w.token, w.tenant_id):
        school = services.create_school("Greenfield Mixed Boarding College", "mixed")
        services.create_campus(school.id, "Main campus")
        result = verify_chain()
    assert result == {"ok": True, "checked": 2, "first_bad_seq": None}


def test_failed_transaction_leaves_no_audit_or_data(world):
    w = world()
    with pytest.raises(RuntimeError), tenant_session(w.token, w.tenant_id):
        services.create_school("Rolled back", "day")
        raise RuntimeError("boom")
    with tenant_session(w.token, w.tenant_id):
        assert not School.objects.filter(name="Rolled back").exists()
        assert verify_chain()["checked"] == 0


def test_outbox_never_stores_floats(world):
    w = world()
    with system_session(w.tenant_id, "test outbox"):
        row = outbox.enqueue("fees.receipt.issued", {"amount": Decimal("125000.50"), "currency": "NGN"})
    assert row.payload == {"amount": "125000.50", "currency": "NGN"}


def test_system_session_is_refused_on_the_app_connection(world):
    w = world()
    with pytest.raises(ContextError) as exc, system_session(w.tenant_id, "should fail", using="default"):
        pass
    assert exc.value.code == "LT007"
