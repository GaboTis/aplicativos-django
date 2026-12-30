"""Tests del módulo CAS (funciones puras + generación con registros simulados)."""
import json
from datetime import datetime
from pathlib import Path

from django.test import SimpleTestCase

from apps.procesos.services import cas

TEMPLATE = json.loads((Path(__file__).resolve().parent.parent / "data" / "CAS.json").read_text(encoding="utf-8"))


def make_record(legajo, nombre, cuil=20333444559, nacimiento="1990-05-10", ingreso="2010-03-01"):
    return {
        "NOMBRE y APELLIDO": nombre,
        "CBU": "123",
        "CUIL": cuil,
        "Legajo": legajo,
        "Sexo": "M",
        "Fecha de nacimiento": nacimiento,
        "Teléfono": "2644000000",
        "FECHA DE INGRESO": ingreso,
    }


class CasPureTests(SimpleTestCase):
    def test_split_name(self):
        record = {"NOMBRE y APELLIDO": "PEREZ JUAN MANUEL"}
        cas.split_name(record)
        self.assertEqual(record["Apellido"], "PEREZ".ljust(30, " "))
        self.assertEqual(record["Nombre"], "JUAN MANUEL".ljust(30, " "))

    def test_split_name_una_palabra(self):
        record = {"NOMBRE y APELLIDO": "MARTINEZ"}
        cas.split_name(record)
        self.assertEqual(record["Apellido"], "".ljust(30, " "))
        self.assertEqual(record["Nombre"], "MARTINEZ".ljust(30, " "))

    def test_date_calculation(self):
        year = datetime.now().year
        self.assertEqual(cas.date_calculation(f"{year - 5}-06-01"), 5)

    def test_date_calculation_antes_de_1970(self):
        year = datetime.now().year
        self.assertEqual(cas.date_calculation("1961-12-13"), year - 1961)
        self.assertEqual(cas.date_calculation("1940-03-20"), year - 1940)

    def test_parse_db_result(self):
        year = datetime.now().year
        record = make_record(42, "LOPEZ MARIA", nacimiento=f"{year - 30}-05-10", ingreso=f"{year - 8}-03-01")
        cas.parse_db_result(record)
        self.assertEqual(record["Apellido"], "LOPEZ".ljust(30, " "))
        self.assertEqual(record["Nombre"], "MARIA".ljust(30, " "))
        self.assertEqual(record["Antigüedad"], "08")
        self.assertEqual(record["Edad"], "030")
        self.assertEqual(record["Fecha de nacimiento"], f"{year - 30}0510")
        self.assertEqual(record["CUIL"], "20333444559")
        self.assertEqual(record["Legajo"], "42")  # el template lo alinea a la izquierda (15)

    def test_parse_db_result_fecha_desconocida(self):
        record = make_record(42, "LOPEZ MARIA", nacimiento="1900-01-01")
        cas.parse_db_result(record)
        self.assertEqual(record["Edad"], "000")
        self.assertEqual(record["Fecha de nacimiento"], "00000000")


class CasGenerateTests(SimpleTestCase):
    def test_genera_linea_con_template(self):
        nomina = "   12.345 PEREZ JUAN MANUEL  1.500,00   242.561,03\n"
        records = [make_record(12345, "PEREZ JUAN MANUEL")]

        content, filename, no_match = cas.generate(nomina, records)
        self.assertEqual(no_match, [])
        self.assertRegex(filename, r"^PEE\d{8}\.txt$")

        line = content.decode("ascii").split("\r\n")[0]
        # La app original concatena los campos (ignora "offset" del template):
        # suma de longitudes = 160
        self.assertEqual(len(line), sum(m["length"] for m in TEMPLATE))
        self.assertEqual(line[0:30], "PEREZ".ljust(30, " "))
        self.assertEqual(line[30:60], "JUAN MANUEL".ljust(30, " "))
        self.assertEqual(line[60:63], "DNI")
        self.assertEqual(line[63:85], "123".rjust(22, "0"))
        self.assertEqual(line[85:96], "20333444559")
        self.assertEqual(line[96:111], "12345".ljust(15))  # legajo alineado a la izquierda (PEE oficial)
        # Campos al final (offset por suma de longitudes previas):
        # Sueldo Neto: "242.561,03" → primer punto fuera, comas fuera → 24256103 → zfill 10
        self.assertEqual(line[140:150], "0024256103")
        # Asignación Familiar: "1.500,00" → 150000 → zfill 10
        self.assertEqual(line[150:160], "0000150000")

    def test_linea_sin_match_va_al_log(self):
        nomina = "   99.999 NADIE CONOCIDO          500,00\n"
        records = [make_record(12345, "PEREZ JUAN MANUEL")]

        content, filename, no_match = cas.generate(nomina, records)
        self.assertEqual(len(no_match), 1)
        self.assertEqual(no_match[0], "   99.999 NADIE CONOCIDO          500,00")
        self.assertEqual(content.decode("ascii"), "")

    def test_query_no_hardcodea_la_base(self):
        self.assertNotIn("[liquidacion]", cas.QUERY)
        self.assertIn("[dbo].[si_personal_datos_generales]", cas.QUERY)
        self.assertIn("b.n_documeto = d.n_documento", cas.QUERY)
        self.assertIn("d.apellido", cas.QUERY)
        self.assertIn("d.nombre", cas.QUERY)

    def test_split_name_respeta_columnas_explicitas(self):
        record = {
            "NOMBRE y APELLIDO": "FERNANDEZ RAMIREZ MARIA",
            "Apellido": "FERNANDEZ RAMIREZ",
            "Nombre": "MARIA",
        }
        cas.split_name(record)
        self.assertEqual(record["Apellido"], "FERNANDEZ RAMIREZ".ljust(30, " "))
        self.assertEqual(record["Nombre"], "MARIA".ljust(30, " "))

    def test_genera_con_nombres_explicitos(self):
        nomina = "   12.345 FERNANDEZ RAMIREZ MARIA  1.500,00   242.561,03\n"
        record = make_record(12345, "FERNANDEZ RAMIREZ MARIA")
        record.update({"Apellido": "FERNANDEZ RAMIREZ", "Nombre": "MARIA"})
        content, _, _ = cas.generate(nomina, [record])
        line = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(line[0:30], "FERNANDEZ RAMIREZ".ljust(30, " "))
        self.assertEqual(line[30:60], "MARIA".ljust(30, " "))
        self.assertEqual(len(line), 160)

    def test_nomina_con_saltos_cr_solo(self):
        nomina = "   12.345 PEREZ JUAN MANUEL  1.500,00   242.561,03\r   12.346 LOPEZ ANA  0,00   100,00\r"
        records = [make_record(12345, "PEREZ JUAN MANUEL"), make_record(12346, "LOPEZ ANA")]
        content, _, no_match = cas.generate(nomina, records)
        self.assertEqual(no_match, [])
        self.assertEqual(len(content.decode("ascii").split("\r\n")) - 1, 2)

    def test_conserva_acentos_en_latin1(self):
        nomina = "   12.345 MONTAÑO ADRIANA  0,00   100,00\n"
        record = make_record(12345, "MONTAÑO ADRIANA")
        record.update({"Apellido": "MONTAÑO", "Nombre": "ADRIANA"})
        content, _, _ = cas.generate(nomina, [record])
        linea = content.decode("latin-1").split("\r\n")[0]
        self.assertEqual(len(linea), 160)
        self.assertIn("MONTAÑO", linea)          # se muestra bien al decodificar latin-1
        self.assertIn(b"MONTA\xd1O", content)    # byte 0xD1, como el JS original (Node "ascii")
        self.assertNotIn("?", linea[0:30])
