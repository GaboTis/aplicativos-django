from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from apps.cuentas.roles import GRUPO_ADMIN, GRUPO_USUARIO
import os


class Command(BaseCommand):
    help = "Crea el superusuario inicial y los grupos de roles (idempotente)."

    def handle(self, *args, **options):
        # Grupos de roles
        grupo_admin, _ = Group.objects.get_or_create(name=GRUPO_ADMIN)
        Group.objects.get_or_create(name=GRUPO_USUARIO)
        self.stdout.write("Grupos de roles listos (Administradores / Usuarios).")

        username = os.getenv("ADMIN_USUARIO", "admin")
        password = os.getenv("ADMIN_PASSWORD")
        if User.objects.filter(username=username).exists():
            user = User.objects.get(username=username)
            if user.is_superuser:
                user.groups.add(grupo_admin)
                self.stdout.write(f"El usuario '{username}' ya existe y está en el grupo {GRUPO_ADMIN}.")
            else:
                self.stdout.write(f"El usuario '{username}' ya existe (no es superusuario).")
            return
        if not password:
            self.stdout.write("ADMIN_PASSWORD no definida: no se crea superusuario.")
            return
        user = User.objects.create_superuser(username=username, email=None, password=password)
        user.groups.add(grupo_admin)
        self.stdout.write(f"Superusuario '{username}' creado y asignado al grupo {GRUPO_ADMIN}.")
