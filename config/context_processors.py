from apps.cuentas.roles import modulos_clave_usuario


def modulos_clave(request):
    """Inyecta la lista de claves de módulos accesibles para el menú."""
    if request.user.is_authenticated:
        return {"modulos_clave": modulos_clave_usuario(request.user)}
    return {"modulos_clave": []}
