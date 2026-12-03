from django import forms
from django.contrib.auth.models import User

from .roles import GRUPO_ADMIN, GRUPO_USUARIO

ROLES = [
    (GRUPO_USUARIO, "Usuario"),
    (GRUPO_ADMIN, "Administrador"),
]


class UsuarioForm(forms.ModelForm):
    """Alta de usuario con rol. Solo dos roles: Usuario / Administrador."""

    password = forms.CharField(
        label="Contraseña",
        widget=forms.PasswordInput,
        min_length=8,
        help_text="Mínimo 8 caracteres.",
    )
    rol = forms.ChoiceField(label="Rol", choices=ROLES, initial=GRUPO_USUARIO)

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name"]
        labels = {
            "username": "Usuario",
            "first_name": "Nombre",
            "last_name": "Apellido",
        }

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Ese nombre de usuario ya existe.")
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
            self._aplicar_rol(user)
        return user

    def _aplicar_rol(self, user):
        from django.contrib.auth.models import Group

        user.groups.clear()
        group_name = self.cleaned_data["rol"]
        user.groups.add(Group.objects.get_or_create(name=group_name)[0])


class UsuarioEditarForm(forms.ModelForm):
    """Edición de usuario: nombre, rol y cambio de contraseña opcional."""

    rol = forms.ChoiceField(label="Rol", choices=ROLES)
    password = forms.CharField(
        label="Nueva contraseña (opcional)",
        widget=forms.PasswordInput,
        required=False,
        min_length=8,
        help_text="Dejar en blanco para mantener la actual.",
    )

    class Meta:
        model = User
        fields = ["first_name", "last_name", "is_active"]
        labels = {
            "first_name": "Nombre",
            "last_name": "Apellido",
            "is_active": "Activo",
        }

    def save(self, commit=True):
        user = super().save(commit=False)
        password = self.cleaned_data.get("password")
        if password:
            user.set_password(password)
        if commit:
            user.save()
            self._aplicar_rol(user)
        return user

    def _aplicar_rol(self, user):
        from django.contrib.auth.models import Group

        user.groups.clear()
        group_name = self.cleaned_data["rol"]
        user.groups.add(Group.objects.get_or_create(name=group_name)[0])
