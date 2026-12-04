"""Tenant resolution and the per-request signed context (layer 1 of tenant isolation).

For a request to `<slug>.<BASE_DOMAIN>`:
1. Resolve the slug to a tenant id (ctx.resolve_tenant). Unknown slug -> 404.
2. If a session cookie is present, open the request transaction and enter the
   signed tenant context (ctx.enter_tenant). The database validates the session,
   MFA stage, membership and tenant status on every request.
3. Run the view inside that transaction. A 5xx response rolls the transaction back.

Requests to the bare domain (marketing, health checks) get no tenant context;
any tenant table they touch fails closed with LT001.
"""

from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.http import Http404, JsonResponse

from apps.core.db import resolve_tenant, tenant_session
from apps.core.errors import ContextError


def tenant_slug_from_host(host: str) -> str | None:
    host = host.split(":")[0].lower().rstrip(".")
    suffix = "." + settings.BASE_DOMAIN.lower()
    if not host.endswith(suffix):
        return None
    slug = host[: -len(suffix)]
    if not slug or "." in slug or slug in {"www", "admin", "api", "platform"}:
        return None
    return slug


class TenantContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant_id = None
        request.user_id = None
        slug = tenant_slug_from_host(request.get_host())
        if slug is None:
            return self.get_response(request)

        tenant_id = resolve_tenant(slug)
        if tenant_id is None:
            raise Http404("Unknown school")
        request.tenant_id = tenant_id

        token = request.COOKIES.get(settings.EDU_SESSION_COOKIE)
        if not token:
            # Anonymous on a tenant host: only public pages (login etc.) work; data access fails closed.
            return self.get_response(request)

        try:
            with tenant_session(token, tenant_id) as user_id:
                request.user_id = user_id
                response = self.get_response(request)
                if response.status_code >= 500:
                    transaction.set_rollback(True)
                return response
        except ContextError as err:
            return JsonResponse({"error": err.code, "detail": str(err)}, status=err.http_status)
