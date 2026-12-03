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
