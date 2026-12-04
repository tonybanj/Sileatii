from django.urls import path

from apps.core import views as core_views
from apps.tenancy import views as tenancy_views

urlpatterns = [
    path("healthz", core_views.healthz, name="healthz"),
    path("api/v1/context", tenancy_views.current_context, name="api-context"),
]
