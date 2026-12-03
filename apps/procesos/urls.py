from django.urls import path

from . import views

app_name = "procesos"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("931/", views.afip, name="afip"),
    path("cas/", views.cas_view, name="cas"),
    path("cas2/", views.cas2_view, name="cas2"),
    path("obra-social/", views.obra_social_view, name="obra_social"),
]
