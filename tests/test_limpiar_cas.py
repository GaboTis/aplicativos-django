"""Tests del módulo Limpiar CAS (crudo → nómina limpia)."""
from pathlib import Path

from django.test import SimpleTestCase, TestCase

from apps.procesos.services.limpiar_cas import decodificar, limpiar, output_filename

RAW_SINTETICO = (
    "\x1b0  \x1bM  \x1bC` \n"
    ":            MUNICIPALIDAD DE LA CIUDAD DE RAWSON                              :\n"
    "LISTADO DE CODIGOS CORRESPONDIENTE A: JUNIO 2026\n"
    "99-99          490 TOTAL ASIG. S/APORTES\n"
    "                900 NETO A PAGAR\n"
    ":------------------------------------------------------------------------------:\n"
    "LEGAJO APELLIDO Y NBRE.              490          900          000          000\n"
    ":------------------------------------------------------------------------------:\n"
    "    017 COSTA MIGUEL ANGEL                 1269.203,30\n"
    "    042 CORDOBA ROBERTO JOSE        15,00  2172.233,93\n"
    "    023 VILLAFAÑE GRACIELA E                880.789,10\n"
    + "\n" * 14
    + ":            MUNICIPALIDAD DE LA CIUDAD DE RAWSON                              :\n"
    "LISTADO DE CODIGOS CORRESPONDIENTE A: JUNIO 2026\n"
    "    2.175 DARIEN MOYANO ELIANA               1207.522,59\n"
    "       ** TOTALES **        17201.852,38 82488.172,63\n"
    "CANTIDAD DE EMPLEADOS:  1.020\n"
)


class LimpiarCasPureTests(SimpleTestCase):
    def test_decodificar_cp850(self):
        texto = decodificar(b"VILLAFA\xa5E")  # Ñ en cp850
        self.assertIn("Ñ", texto)

    def test_decodificar_utf8(self):
        self.assertEqual(decodificar("MUNICIPALIDAD Ñ".encode("utf-8")), "MUNICIPALIDAD Ñ")

    def test_output_filename_con_mes(self):
        self.assertEqual(output_filename("JUNIO 2026"), "CAS_JUNIO2026_limpia.txt")

    def test_output_filename_sin_mes(self):
        self.assertRegex(output_filename(), r"^CAS_\d{8}_limpia\.txt$")


class LimpiarCasCrudoTests(SimpleTestCase):
    def test_limpiar_sintetico(self):
        content, filename, stats = limpiar(RAW_SINTETICO.encode("cp850"))
        lineas = [l for l in content.decode("utf-8").split("\r\n") if l]
        self.assertEqual(len(lineas), 4)  # 3 registros pág 1 + 1 pág 2
        self.assertEqual(lineas[0], "    017 COSTA MIGUEL ANGEL                 1269.203,30")
        self.assertIn("VILLAFAÑE", lineas[2])
        self.assertEqual(lineas[3], "    2.175 DARIEN MOYANO ELIANA               1207.522,59")
        self.assertEqual(filename, "CAS_JUNIO2026_limpia.txt")
        self.assertEqual(stats["registros"], 4)
        self.assertEqual(stats["paginas"], 2)
        self.assertEqual(stats["mes"], "JUNIO 2026")
        # descartadas = residuo ESC + título + subtítulo + 2 leyendas + 2 separadores
        # + header de columnas + página 2 + totales + cantidad de empleados = 12
        self.assertEqual(stats["descartadas"], 12)

    def test_sin_registros_devuelve_vacio(self):
        content, _, stats = limpiar(b"MUNICIPALIDAD DE LA CIUDAD DE RAWSON\nLISTADO\n")
        self.assertEqual(content, b"")
        self.assertEqual(stats["registros"], 0)


class LimpiarCasArchivoRealTests(SimpleTestCase):
    """Integración con el crudo real (si está disponible en el repo)."""

    def test_archivo_real_junio_2026(self):
        raiz = Path(__file__).resolve().parent.parent
        crudo = raiz / "CAS" / "CAS" / "Archivo para cas (1).txt"
        if not crudo.exists():
            self.skipTest("archivo crudo real no disponible")
        content, filename, stats = limpiar(crudo.read_bytes())
        self.assertEqual(stats["mes"], "JUNIO 2026")
        self.assertEqual(stats["registros"], 1020)
        self.assertEqual(stats["paginas"], 14)
        self.assertEqual(stats["descartadas"], 100)
        self.assertEqual(filename, "CAS_JUNIO2026_limpia.txt")
        lineas = content.decode("utf-8").split("\r\n")
        self.assertEqual(lineas[0], "   017 COSTA MIGUEL ANGEL                 1269.203,30")
        self.assertIn(" 2.212 AMOROS ACUÑA OSCAR A               1152.765,45", lineas)

class LimpiarCasExportTests(SimpleTestCase):
    def _contenido(self):
        from apps.procesos.services.limpiar_cas import limpiar
        content, _, _ = limpiar(RAW_SINTETICO.encode("cp850"))
        return content

    def test_exportar_txt_es_el_mismo(self):
        from apps.procesos.services.limpiar_cas import exportar
        self.assertEqual(exportar(self._contenido(), "txt"), self._contenido())

    def test_exportar_docx(self):
        from apps.procesos.services.limpiar_cas import exportar
        doc = exportar(self._contenido(), "docx", "Titulo")
        self.assertTrue(doc.startswith(b"PK"))
        from docx import Document
        import io
        parrafos = [p.text for p in Document(io.BytesIO(doc)).paragraphs if p.text]
        self.assertIn("Titulo", parrafos[0])
        self.assertIn("COSTA MIGUEL ANGEL", "\n".join(parrafos))

    def test_exportar_pdf(self):
        from apps.procesos.services.limpiar_cas import exportar
        pdf = exportar(self._contenido(), "pdf", "Titulo")
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 500)
        self.assertIn(b"%%EOF", pdf[-200:])  # los streams van comprimidos

    def test_nombre_para_formato(self):
        from apps.procesos.services.limpiar_cas import nombre_para
        self.assertEqual(nombre_para("docx", "CAS_JUNIO2026_limpia.txt"),
                         "CAS_JUNIO2026_limpia.docx")
        self.assertEqual(nombre_para("pdf", "CAS_JUNIO2026_limpia.txt"),
                         "CAS_JUNIO2026_limpia.pdf")


class LimpiarCasFlujoWebTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_superuser("lcadmin", "x@x.com", "pass12345")
        self.client.login(username="lcadmin", password="pass12345")

    def _post_crudo(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        archivo = SimpleUploadedFile("crudo.txt", RAW_SINTETICO.encode("cp850"),
                                     content_type="text/plain")
        return self.client.post("/limpiar-cas/", {"crudo": archivo})

    def test_flujo_comparacion_y_exportaciones(self):
        r = self._post_crudo()
        self.assertRedirects(r, "/limpiar-cas/resultado/")
        r = self.client.get("/limpiar-cas/resultado/")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        self.assertIn("Comparación", html)
        self.assertIn("COSTA MIGUEL ANGEL", html)
        self.assertIn("MUNICIPALIDAD DE LA CIUDAD DE RAWSON", html)  # el crudo visible
        for fmt, tipo, magico in [("txt", "text/plain", b"COSTA MIGUEL ANGEL"),
                                  ("docx", "application/vnd.openxmlformats-officedocument"
                                           ".wordprocessingml.document", b"PK"),
                                  ("pdf", "application/pdf", b"%PDF")]:
            r = self.client.get(f"/limpiar-cas/exportar/?formato={fmt}")
            self.assertEqual(r.status_code, 200, fmt)
            self.assertIn(tipo, r["Content-Type"])
            self.assertIn("CAS_JUNIO2026_limpia", r["Content-Disposition"])
            self.assertTrue(bytes(r.content).startswith(magico) or magico in bytes(r.content))

    def test_resultado_sin_sesion_redirige(self):
        r = self.client.get("/limpiar-cas/resultado/")
        self.assertRedirects(r, "/limpiar-cas/")
