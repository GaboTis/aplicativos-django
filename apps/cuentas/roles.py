"""Roles y acceso a módulos.

Solo hay dos roles: Administrador y Usuario.
- Administrador: accede a todos los módulos + administración de usuarios.
- Usuario: accede a los módulos de proceso (931, CAS, CAS2, Obra Social).
"""
from django.contrib.auth.models import User

GRUPO_ADMIN = "Administradores"
GRUPO_USUARIO = "Usuarios"

MODULOS_PROCESO = ("931", "cas", "limpiar_cas", "cas2", "obra_social")
MODULO_USUARIOS = "usuarios"


def es_admin(user: User) -> bool:
    """True si el usuario es superusuario o pertenece al grupo Administradores."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name=GRUPO_ADMIN).exists()


def es_usuario(user: User) -> bool:
    """True si el usuario pertenece al grupo Usuarios (sin ser admin)."""
    if not user.is_authenticated or es_admin(user):
        return False
    return user.groups.filter(name=GRUPO_USUARIO).exists()


def usuario_tiene_modulo(user: User, modulo: str) -> bool:
    """Acceso por rol: admin → todo; usuario → módulos de proceso."""
    if not user.is_authenticated:
        return False
    if modulo == MODULO_USUARIOS:
        return es_admin(user)
    if es_admin(user):
        return True
    return modulo in MODULOS_PROCESO and es_usuario(user)


def modulos_clave_usuario(user: User) -> list[str]:
    """Claves de módulos visibles en el menú para el usuario."""
    if not user.is_authenticated:
        return []
    if es_admin(user):
        return [*MODULOS_PROCESO, MODULO_USUARIOS]
    if es_usuario(user):
        return list(MODULOS_PROCESO)
    return []
