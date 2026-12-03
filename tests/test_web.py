"""Tests web: autenticación, control de acceso por roles y endpoints."""
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from apps.cuentas.roles import GRUPO_ADMIN, GRUPO_USUARIO


def build_line(specs, width=500):
    line = [" "] * width
    for offset, value in specs:
        for i, ch in enumerate(value):
            line[offset + i] = ch
    return "".join(line)


class AuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("empleado", password="clave12345")
        for name in (GRUPO_ADMIN, GRUPO_USUARIO):
            Group.objects.create(name=name)

    def test_paginas_requieren_login(self):
        for url in ("/", "/931/", "/cas/", "/cas2/", "/obra-social/", "/cuentas/usuarios/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn("/cuentas/login/", response["Location"])

    def test_login_y_logout(self):
        response = self.client.post(reverse("cuentas:login"), {"username": "empleado", "password": "clave12345"})
        self.assertEqual(response.status_code, 302)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        response = self.client.post(reverse("cuentas:logout"))
        self.assertEqual(response.status_code, 302)
        self.client.get("/")
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)

    def test_usuario_sin_rol_no_accede_a_modulos(self):
        self.client.login(username="empleado", password="clave12345")
        response = self.client.get("/931/")
        self.assertEqual(response.status_code, 302)  # redirige al inicio
        self.assertEqual(response["Location"], reverse("procesos:inicio"))
        response = self.client.get("/")
        self.assertNotContains(response, "/931/")

    def test_usuario_con_rol_accede_a_todos_los_procesos(self):
        self.client.login(username="empleado", password="clave12345")
        self.user.groups.add(Group.objects.get(name=GRUPO_USUARIO))
        for url in ("/931/", "/cas/", "/cas2/", "/obra-social/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
        # Pero no puede administrar usuarios
        response = self.client.get("/cuentas/usuarios/")
        self.assertEqual(response.status_code, 302)

    def test_superusuario_accede_a_todo(self):
        User.objects.create_superuser("root", password="clave12345")
        self.client.login(username="root", password="clave12345")
        for url in ("/931/", "/cas/", "/cas2/", "/obra-social/", "/cuentas/usuarios/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_admin_por_grupo_accede_a_usuarios(self):
        admin = User.objects.create_user("jefa", password="clave12345")
        admin.groups.add(Group.objects.get(name=GRUPO_ADMIN))
        self.client.login(username="jefa", password="clave12345")
        response = self.client.get("/cuentas/usuarios/")
        self.assertEqual(response.status_code, 200)
        response = self.client.get("/931/")
        self.assertEqual(response.status_code, 200)


class UsuariosModuleTests(TestCase):
    """Módulo de administración de usuarios: solo dos roles."""

    def setUp(self):
        self.admin = User.objects.create_superuser("root", password="clave12345")
        Group.objects.get_or_create(name=GRUPO_ADMIN)
        Group.objects.get_or_create(name=GRUPO_USUARIO)
        self.client.login(username="root", password="clave12345")

    def test_listar_usuarios(self):
        User.objects.create_user("ana", password="clave12345")
        response = self.client.get("/cuentas/usuarios/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "root")
        self.assertContains(response, "ana")

    def test_crear_usuario_con_rol(self):
        response = self.client.post(reverse("cuentas:usuario_crear"), {
            "username": "carlos",
            "first_name": "Carlos",
            "last_name": "Pérez",
            "password": "clave987654",
            "rol": GRUPO_USUARIO,
        })
        self.assertEqual(response.status_code, 302)
        carlos = User.objects.get(username="carlos")
        self.assertTrue(carlos.check_password("clave987654"))
        self.assertTrue(carlos.groups.filter(name=GRUPO_USUARIO).exists())
        self.assertFalse(carlos.groups.filter(name=GRUPO_ADMIN).exists())

    def test_crear_admin_y_accede_a_usuarios(self):
        self.client.post(reverse("cuentas:usuario_crear"), {
            "username": "maria",
            "first_name": "María",
            "last_name": "Gómez",
            "password": "clave987654",
            "rol": GRUPO_ADMIN,
        })
        maria = User.objects.get(username="maria")
        self.assertTrue(maria.groups.filter(name=GRUPO_ADMIN).exists())

    def test_cambiar_rol_de_usuario(self):
        ana = User.objects.create_user("ana", password="clave12345")
        ana.groups.add(Group.objects.get(name=GRUPO_USUARIO))
        response = self.client.post(reverse("cuentas:usuario_editar", args=[ana.pk]), {
            "first_name": "Ana",
            "last_name": "López",
            "is_active": "on",
            "rol": GRUPO_ADMIN,
            "password": "",
        })
        self.assertEqual(response.status_code, 302)
        ana.refresh_from_db()
        self.assertTrue(ana.groups.filter(name=GRUPO_ADMIN).exists())
        self.assertFalse(ana.groups.filter(name=GRUPO_USUARIO).exists())

    def test_desactivar_usuario(self):
        ana = User.objects.create_user("ana", password="clave12345")
        ana.groups.add(Group.objects.get(name=GRUPO_USUARIO))
        self.client.post(reverse("cuentas:usuario_editar", args=[ana.pk]), {
            "first_name": "Ana",
            "last_name": "López",
            "rol": GRUPO_USUARIO,
            "password": "",
        })
        ana.refresh_from_db()
        self.assertFalse(ana.is_active)
        # No puede loguearse
        self.client.logout()
        ok = self.client.login(username="ana", password="clave12345")
        self.assertFalse(ok)

    def test_no_puede_quitarse_el_rol_admin_a_si_mismo(self):
        self.client.post(reverse("cuentas:usuario_editar", args=[self.admin.pk]), {
            "first_name": "",
            "last_name": "",
            "rol": GRUPO_USUARIO,
            "password": "",
        })
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_superuser)  # superuser conserva admin implícito

    def test_cambio_de_contrasena(self):
        ana = User.objects.create_user("ana", password="clave12345")
        ana.groups.add(Group.objects.get(name=GRUPO_USUARIO))
        self.client.post(reverse("cuentas:usuario_editar", args=[ana.pk]), {
            "first_name": "Ana",
            "last_name": "López",
            "is_active": "on",
            "rol": GRUPO_USUARIO,
            "password": "nuevaclave99",
        })
        ana.refresh_from_db()
        self.assertTrue(ana.check_password("nuevaclave99"))


class EndpointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("root", password="clave12345")
        self.client.login(username="root", password="clave12345")

    def test_931_upload_descarga_archivo(self):
        sueldo = build_line([
            (4, "20333444559"),
            (42, "123456.78"),
            (178, "PEREZ JUAN MANUEL"),
        ]) + "\n"
        response = self.client.post("/931/", {
            "sueldo": SimpleUploadedFile("sueldo.txt", sueldo.encode("utf-8"), content_type="text/plain"),
            "tope": "100000",
        })
        self.assertEqual(response.status_code, 200)
        self.assertRegex(response["Content-Disposition"], r"931-\d{8}\.txt")
        line = response.content.split(b"\r\n")[0]
        self.assertEqual(len(line), 499)
        self.assertEqual(line[:11], b"20333444559")

    def test_931_sin_archivo_muestra_error(self):
        response = self.client.post("/931/", {"tope": "100000"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Revisá los campos marcados")

    def test_cas2_upload(self):
        response = self.client.post("/cas2/", {
            "cas": SimpleUploadedFile("cas.txt", b"DNI123456789000000000012345\n", content_type="text/plain"),
            "prestamo": SimpleUploadedFile("prestamo.txt", b"   12.345 PEREZ JUAN        150.000,75\n", content_type="text/plain"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"DNI12345678900000000001234500\r\n")

    def test_obra_social_upload(self):
        response = self.client.post("/obra-social/", {
            "cds": SimpleUploadedFile("cds.txt", b"DNI123456789000000000012345ABCDEFGHIJ\n", content_type="text/plain"),
            "ordenes": SimpleUploadedFile("ordenes.txt", b"   12.345 PEREZ JUAN        150.000,75\n", content_type="text/plain"),
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"DNI1234567890000000000123450015000075\r\n")

    def test_healthz(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_registro_de_proceso_se_audita(self):
        from apps.procesos.models import RegistroProceso

        sueldo = build_line([(4, "20333444559"), (42, "80000.00"), (178, "LOPEZ MARIA")]) + "\n"
        self.client.post("/931/", {
            "sueldo": SimpleUploadedFile("sueldo.txt", sueldo.encode("utf-8"), content_type="text/plain"),
        })
        self.assertEqual(RegistroProceso.objects.count(), 1)
        registro = RegistroProceso.objects.get()
        self.assertEqual(registro.usuario.username, "root")
        self.assertEqual(registro.modulo, "931")
        # el archivo termina con \n → 2 registros (comportamiento idéntico al original)
        self.assertEqual(registro.lineas, 2)
