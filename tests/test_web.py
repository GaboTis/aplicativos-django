"""Tests web: autenticación, control de acceso por grupos y endpoints."""
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse


def build_line(specs, width=500):
    line = [" "] * width
    for offset, value in specs:
        for i, ch in enumerate(value):
            line[offset + i] = ch
    return "".join(line)


class AuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("empleado", password="clave12345")
        for name in ("modulo_931", "modulo_cas", "modulo_cas2", "modulo_obra_social"):
            Group.objects.create(name=name)

    def test_paginas_requieren_login(self):
        for url in ("/", "/931/", "/cas/", "/cas2/", "/obra-social/"):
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
        self.client.get("/")  # sin sesión
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)

    def test_sin_grupo_no_accede_al_modulo(self):
        self.client.login(username="empleado", password="clave12345")
        response = self.client.get("/931/")
        self.assertEqual(response.status_code, 302)  # redirige al inicio
        self.assertEqual(response["Location"], reverse("procesos:inicio"))

    def test_con_grupo_accede(self):
        self.client.login(username="empleado", password="clave12345")
        self.user.groups.add(Group.objects.get(name="modulo_931"))
        response = self.client.get("/931/")
        self.assertEqual(response.status_code, 200)

    def test_superusuario_accede_a_todo(self):
        admin = User.objects.create_superuser("root", password="clave12345")
        self.client.login(username="root", password="clave12345")
        for url in ("/931/", "/cas/", "/cas2/", "/obra-social/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)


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
