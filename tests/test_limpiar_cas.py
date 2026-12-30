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
        # descartadas = título + subtítulo + 2 leyendas + 2 separadores
        # + header de columnas + página 2 + totales + cantidad de empleados = 11
        # (la línea de códigos ESC queda vacía y no cuenta)
        self.assertEqual(stats["descartadas"], 11)

    def test_sin_registros_devuelve_vacio(self):
        content, _, stats = limpiar(b"MUNICIPALIDAD DE LA CIUDAD DE RAWSON\nLISTADO\n")
        self.assertEqual(content, b"")
        self.assertEqual(stats["registros"], 0)

    def test_crudo_visible_sin_codigos_de_impresion(self):
        from apps.procesos.services.limpiar_cas import crudo_visible
        visible = crudo_visible(RAW_SINTETICO.encode("cp850"))
        for basura in ("\x1b", "\x0c", "¶", "`"):
            self.assertNotIn(basura, visible)
        self.assertTrue(visible.startswith(":            MUNICIPALIDAD"))
        self.assertIn("017 COSTA MIGUEL ANGEL", visible)
        self.assertIn("2.175 DARIEN MOYANO ELIANA", visible)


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

    def _post_crudo(self, padron=None, liquidacion=None):
        from django.core.files.uploadedfile import SimpleUploadedFile
        archivo = SimpleUploadedFile("crudo.txt", RAW_SINTETICO.encode("cp850"),
                                     content_type="text/plain")
        datos = {"crudo": archivo}
        if padron:
            datos["padron"] = padron
        if liquidacion:
            datos["liquidacion"] = liquidacion
        return self.client.post("/limpiar-cas/", datos)

    def _archivo_xlsx(self, nombre, contenido):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return SimpleUploadedFile(
            nombre, contenido,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    def _padron_xlsx(self) -> bytes:
        import io
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["APELLIDO", "NOMBRE", "CBU", "CUIL", "Legajo", "Sexo",
                   "EDAD", "FECHA_NACIMENTO", "TELEFONO", "ANTIGÜEDAD"])
        ws.append(["CORDOBA", "ROBERTO JOSE", "045000700280007134", "20147141360", 42, "M",
                   "047", "19761125", "2644000000", "12"])
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def test_flujo_comparacion_y_exportaciones_sin_padron(self):
        r = self._post_crudo()
        self.assertRedirects(r, "/limpiar-cas/resultado/")
        r = self.client.get("/limpiar-cas/resultado/")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode("utf-8")
        self.assertIn("Comparación", html)
        self.assertIn("PEE normalizado", html)
        self.assertIn("160 col", html)
        self.assertIn("Deslizá horizontalmente", html)
        self.assertIn("COSTA", html)
        self.assertIn("MUNICIPALIDAD DE LA CIUDAD DE RAWSON", html)  # el crudo visible
        self.assertIn("sin padrón", html)
        self.assertNotIn("¶", html)  # sin artefactos de códigos de impresión
        for fmt, tipo, magico in [("txt", "text/plain", b"COSTA"),
                                  ("docx", "application/vnd.openxmlformats-officedocument"
                                           ".wordprocessingml.document", b"PK"),
                                  ("pdf", "application/pdf", b"%PDF")]:
            r = self.client.get(f"/limpiar-cas/exportar/?formato={fmt}")
            self.assertEqual(r.status_code, 200, fmt)
            self.assertIn(tipo, r["Content-Type"])
            self.assertRegex(r["Content-Disposition"], r"PEE\d{8}")
            self.assertTrue(bytes(r.content).startswith(magico) or magico in bytes(r.content))

    def test_flujo_con_padron_genera_pee_completo(self):
        padron = self._archivo_xlsx("padron.xlsx", self._padron_xlsx())
        r = self._post_crudo(padron)
        self.assertRedirects(r, "/limpiar-cas/resultado/")
        html = self.client.get("/limpiar-cas/resultado/").content.decode("utf-8")
        self.assertIn("personas", html)
        self.assertIn("Padrón", html)
        self.assertIn("20147141360", html)  # CUIL del padrón (11 columnas)
        txt = self.client.get("/limpiar-cas/exportar/?formato=txt")
        linea = txt.content.decode("utf-8").split("\r\n")[0]
        self.assertEqual(len(linea), 160)
        self.assertEqual(linea[0:30], "CORDOBA".ljust(30, " "))
        self.assertEqual(linea[140:150], "0217223393")  # neto 2.172.233,93 → dígitos + zfill 10

    def test_flujo_con_padron_y_liquidacion_usa_neto_de_cobro(self):
        import io
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["LEGAJO", "APELLIDO Y NBRE", "ASIG FAM", "NETO DE COBRO"])
        ws.append([42, "CORDOBA ROBERTO JOSE", "", "1500.00"])
        buf = io.BytesIO()
        wb.save(buf)

        padron = self._archivo_xlsx("padron.xlsx", self._padron_xlsx())
        liquidacion = self._archivo_xlsx("CAS2606.xlsx", buf.getvalue())
        r = self._post_crudo(padron, liquidacion)
        self.assertRedirects(r, "/limpiar-cas/resultado/")
        html = self.client.get("/limpiar-cas/resultado/").content.decode("utf-8")
        self.assertIn("Liquidación", html)
        self.assertIn("NETO DE COBRO", html)
        self.assertNotIn("Los importes salen del crudo", html)
        txt = self.client.get("/limpiar-cas/exportar/?formato=txt")
        linea = txt.content.decode("utf-8").split("\r\n")[0]
        self.assertEqual(linea[140:150], "0000150000")  # NETO DE COBRO: 1500.00 → 150000 centavos

    def test_excel_de_padron_invalido_avisa_sin_romper(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        malo = SimpleUploadedFile("padron.xlsx", b"esto no es un excel",
                                  content_type="application/octet-stream")
        r = self._post_crudo(padron=malo)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "No se pudo leer el padrón")

    def test_excel_de_liquidacion_invalido_avisa_sin_romper(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        malo = SimpleUploadedFile("CAS2606.xlsx", b"esto no es un excel",
                                  content_type="application/octet-stream")
        r = self._post_crudo(liquidacion=malo)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "No se pudo leer la liquidación")

    def test_resultado_sin_sesion_redirige(self):
        r = self.client.get("/limpiar-cas/resultado/")
        self.assertRedirects(r, "/limpiar-cas/")


class PadronYPeoTests(SimpleTestCase):
    def test_nomina_normalizada_digitos(self):
        from apps.procesos.services.limpiar_cas import nomina_normalizada
        out = nomina_normalizada("    042 CORDOBA ROBERTO JOSE        15,00  2172.233,93\n")
        self.assertNotIn("15,00", out)
        self.assertIn("1500 217223393", out)
        self.assertIn("42 CORDOBA ROBERTO JOSE", out)

    def test_generar_pee_160_columnas(self):
        from apps.procesos.services.limpiar_cas import generar_pee
        records = [{
            "NOMBRE y APELLIDO": "CORDOBA ROBERTO JOSE", "CBU": "045000700280007134",
            "CUIL": "20147141360", "Legajo": "42", "Sexo": "M",
            "Fecha de nacimiento": "1976-11-25", "Teléfono": "2644000000",
            "FECHA DE INGRESO": "2014-01-01",
        }]
        content, filename, no_match = generar_pee(
            "    042 CORDOBA ROBERTO JOSE        15,00  2172.233,93\n", records)
        self.assertEqual(no_match, [])
        self.assertRegex(filename, r"^PEE\d{8}\.txt$")
        linea = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(len(linea), 160)
        self.assertEqual(linea[0:30], "CORDOBA".ljust(30, " "))
        self.assertEqual(linea[96:111], "42".ljust(15))
        self.assertEqual(linea[140:150], "0217223393")   # sueldo neto sin separadores
        self.assertEqual(linea[150:160], "0000001500")   # asignación familiar

    def test_generar_pee_sin_padron_defaults(self):
        from apps.procesos.services.limpiar_cas import generar_pee_sin_padron
        content = generar_pee_sin_padron("    017 COSTA MIGUEL ANGEL                 1269.203,30\n")
        linea = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(len(linea), 160)
        self.assertEqual(linea[0:30], "COSTA".ljust(30, " "))
        self.assertEqual(linea[96:111], "17".ljust(15))
        self.assertEqual(linea[140:150], "0126920330")
        self.assertEqual(linea[60:63], "DNI")
        self.assertEqual(linea[63:85], "0" * 22)  # CBU vacío → ceros
        self.assertEqual(linea[112:115], "000")   # edad
        self.assertEqual(linea[115:123], "00000000")  # fecha desconocida
        self.assertEqual(linea[138:140], "00")    # antigüedad

    def test_leer_padron_union_todo(self):
        import io
        from openpyxl import Workbook
        from apps.procesos.services.padron import leer_padron
        wb = Workbook()
        ws = wb.active
        ws.append(["APELLIDO", "Union_todo08_NOMBRE", "CBU", "CUIL", "Legajo", "Sexo",
                   "EDAD", "FECHA_NACIMENTO", "TELEFONO", "ANTIGÜEDAD"])
        ws.append(["PEREYRA", "JORGE ALBERTO", "045000700280007134", "20136084535", 190, "M",
                   "065", "19591125", "2644000000", "42"])
        buf = io.BytesIO()
        wb.save(buf)
        registros, stats = leer_padron(buf.getvalue())
        self.assertEqual(stats["registros"], 1)
        r = registros[0]
        self.assertEqual(r["NOMBRE y APELLIDO"], "PEREYRA JORGE ALBERTO")
        self.assertEqual(r["Apellido"], "PEREYRA")
        self.assertEqual(r["Nombre"], "JORGE ALBERTO")
        self.assertEqual(r["CUIL"], "20136084535")
        self.assertEqual(r["Fecha de nacimiento"], "1959-11-25")
        self.assertEqual(r["Legajo"], "190")
        self.assertTrue(r["FECHA DE INGRESO"].endswith("-07-01"))

    def test_leer_padron_planilla_personal(self):
        import io
        from openpyxl import Workbook
        from apps.procesos.services.padron import leer_padron
        wb = Workbook()
        ws = wb.active
        ws.append(["LEGAJO", "APELLIDO Y NOMBRE", "CUIL", "DNI", "SEXO", "REG"])
        ws.append([17, "COSTA MIGUEL ANGEL", "20147141360", "14714136", "M", "1"])
        buf = io.BytesIO()
        wb.save(buf)
        registros, stats = leer_padron(buf.getvalue())
        self.assertEqual(stats["registros"], 1)
        self.assertEqual(registros[0]["Legajo"], "17")
        self.assertEqual(registros[0]["NOMBRE y APELLIDO"], "COSTA MIGUEL ANGEL")
        self.assertEqual(stats["sin_cuil"], 0)

class LiquidacionTests(SimpleTestCase):
    def test_leer_liquidacion(self):
        import io
        from openpyxl import Workbook
        from apps.procesos.services.padron import leer_liquidacion
        wb = Workbook()
        ws = wb.active
        ws.append(["LEGAJO", "APELLIDO Y NBRE", "ASIG FAM", "NETO DE COBRO"])
        ws.append([17, "COSTA MIGUEL ANGEL", "", "1182488.33"])
        buf = io.BytesIO()
        wb.save(buf)
        datos, stats = leer_liquidacion(buf.getvalue())
        self.assertEqual(stats["registros"], 1)
        self.assertEqual(datos["17"], {"neto": "118248833", "asig": ""})

    def test_generar_pee_usa_neto_de_liquidacion(self):
        from apps.procesos.services.limpiar_cas import generar_pee
        records = [{
            "NOMBRE y APELLIDO": "COSTA MIGUEL ANGEL", "CBU": "045000700280007134",
            "CUIL": "20147141360", "Legajo": "17", "Sexo": "M",
            "Fecha de nacimiento": "1961-12-13", "Teléfono": "2644000000",
            "FECHA DE INGRESO": "2012-01-01",
        }]
        liquidacion = {"17": {"neto": "118248833", "asig": "0"}}
        content, _, _ = generar_pee(
            "    017 COSTA MIGUEL ANGEL                 1269.203,30\n", records, liquidacion)
        linea = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(linea[140:150], "0118248833")   # NETO DE COBRO, no el del crudo
        self.assertEqual(linea[150:160], "0000000000")
