from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from django.conf import settings
import os


class Command(BaseCommand):
    help = "Crea el superusuario inicial y los grupos de módulos (idempotente)."

    def handle(self, *args, **options):
        # Grupos de módulos
        for group_name in settings.MODULO_GROUPS.values():
            Group.objects.get_or_create(name=group_name)
        self.stdout.write("Grupos de módulos listos.")

        username = os.getenv("ADMIN_USUARIO", "admin")
        password = os.getenv("ADMIN_PASSWORD")
        if not password:
            self.stdout.write("ADMIN_PASSWORD no definida: no se crea superusuario.")
            return
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"El usuario '{username}' ya existe.")
            return
        User.objects.create_superuser(username=username, email=None, password=password)
        self.stdout.write(f"Superusuario '{username}' creado.")
