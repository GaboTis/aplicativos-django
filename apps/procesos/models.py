from django.conf import settings
from django.contrib.auth.models import User
from django.db import models


class RegistroProceso(models.Model):
    """Auditoría: quién generó cada archivo y cuándo."""

    usuario = models.ForeignKey(User, on_delete=models.CASCADE, related_name="procesos")
    modulo = models.CharField(max_length=20)
    archivo = models.CharField(max_length=120)
    lineas = models.IntegerField(default=0)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name = "registro de proceso"
        verbose_name_plural = "registros de procesos"

    def __str__(self):
        return f"{self.usuario} → {self.modulo} ({self.archivo})"


def usuario_tiene_modulo(user, modulo: str) -> bool:
    """True si el usuario es superusuario o pertenece al grupo del módulo."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    group = settings.MODULO_GROUPS.get(modulo)
    return bool(group) and user.groups.filter(name=group).exists()


def modulos_del_usuario(user) -> list[str]:
    """Lista de claves de módulos accesibles por el usuario."""
    return [m for m in settings.MODULO_GROUPS if usuario_tiene_modulo(user, m)]
