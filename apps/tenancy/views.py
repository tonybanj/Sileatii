from django.http import JsonResponse

from apps.core.context import current_tenant_id, current_user_id

from .models import School


def current_context(request):
    """Who am I and which school am I in. Proves the three isolation layers end to end."""
    if current_tenant_id() is None:
        return JsonResponse({"error": "LT001", "detail": "sign in required"}, status=401)
    schools = list(School.objects.order_by("name").values_list("name", flat=True))
    return JsonResponse({"tenant_id": str(current_tenant_id()), "user_id": str(current_user_id()), "schools": schools})
