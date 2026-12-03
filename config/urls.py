from django.contrib import admin
from django.urls import include, path

from apps.cuentas.views import healthz

urlpatterns = [
    path("admin/", admin.site.urls),
    path("healthz", healthz, name="healthz"),
    path("cuentas/", include("apps.cuentas.urls")),
    path("", include("apps.procesos.urls")),
]
