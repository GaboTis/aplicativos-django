from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .forms import UsuarioEditarForm, UsuarioForm
from .roles import GRUPO_ADMIN, GRUPO_USUARIO, es_admin


def healthz(request):
    """Healthcheck para Coolify."""
    return JsonResponse({"status": "ok"})


def admin_requerido(view_func):
    """Decorador: solo administradores (rol Administradores o superusuario)."""

    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("cuentas:login")
        if not es_admin(request.user):
            messages.error(request, "Solo los administradores pueden gestionar usuarios.")
            return redirect("procesos:inicio")
        return view_func(request, *args, **kwargs)

    return wrapper


@admin_requerido
def usuarios_lista(request):
    usuarios = []
    for u in User.objects.prefetch_related("groups").order_by("username"):
        usuarios.append({"user": u, "es_admin": es_admin(u)})
    return render(request, "cuentas/usuarios.html", {"usuarios": usuarios})


@admin_requerido
def usuario_crear(request):
    if request.method == "POST":
        form = UsuarioForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, f"Usuario '{user.username}' creado.")
            return redirect("cuentas:usuarios")
    else:
        form = UsuarioForm()
    return render(request, "cuentas/usuario_form.html", {"form": form, "titulo": "Nuevo usuario", "modo": "crear"})


@admin_requerido
def usuario_editar(request, pk):
    user = get_object_or_404(User, pk=pk)
    es_uno_mismo = request.user.pk == user.pk
    if request.method == "POST":
        form = UsuarioEditarForm(request.POST, instance=user)
        if form.is_valid():
            rol = form.cleaned_data["rol"]
            # Protección: no desactivarse ni quitarse el rol de admin a uno mismo
            if es_uno_mismo and (not form.cleaned_data["is_active"] or (rol != GRUPO_ADMIN and not request.user.is_superuser)):
                messages.error(request, "No podés desactivarte ni quitarte el rol de administrador a vos mismo.")
            else:
                form.save()
                messages.success(request, f"Usuario '{user.username}' actualizado.")
                return redirect("cuentas:usuarios")
    else:
        form = UsuarioEditarForm(
            instance=user,
            initial={"rol": GRUPO_ADMIN if es_admin(user) else GRUPO_USUARIO},
        )
    return render(
        request,
        "cuentas/usuario_form.html",
        {"form": form, "titulo": f"Editar {user.username}", "modo": "editar", "usuario": user},
    )
