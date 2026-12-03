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
        self.assertEqual(record["Legajo"], "000000000000042")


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
        self.assertEqual(line[96:111], "000000000012345")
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
