from django.contrib import admin

from .models import RegistroProceso


@admin.register(RegistroProceso)
class RegistroProcesoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "modulo", "archivo", "lineas", "creado")
    list_filter = ("modulo", "usuario")
    search_fields = ("archivo", "usuario__username")
    readonly_fields = ("usuario", "modulo", "archivo", "lineas", "creado")

    def has_add_permission(self, request):
        return False
