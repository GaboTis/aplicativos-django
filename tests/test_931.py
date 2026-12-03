"""Tests del módulo 931 — byte a byte contra la app original (Node)."""
import json
from pathlib import Path

from django.test import SimpleTestCase

from apps.procesos.services import form931

TEMPLATE = json.loads((Path(__file__).resolve().parent.parent / "data" / "931.json").read_text(encoding="utf-8"))


def field_slice(line: str, name: str) -> str:
    f = next(f for f in TEMPLATE if f["name"] == name)
    return line[f["offset"]: f["offset"] + f["length"]]


def build_line(specs, width=500):
    line = [" "] * width
    for offset, value in specs:
        for i, ch in enumerate(value):
            line[offset + i] = ch
    return "".join(line)


class Form931Tests(SimpleTestCase):
    def test_sueldo_y_aguinaldo_con_tope(self):
        sueldo = build_line([
            (4, "20333444559"),
            (42, "123456.78"),
            (178, "PEREZ JUAN MANUEL"),
        ]) + "\n"
        aguinaldo = build_line([
            (4, "20333444559"),
            (42, "5000.50"),
        ], 100) + "\n"

        content = form931.process(sueldo, aguinaldo, "100000")
        lines = content.decode("ascii").split("\r\n")
        self.assertEqual(len(lines), 3)  # 1 registro + línea final vacía

        line = lines[0]
        self.assertEqual(len(line), 499)
        self.assertEqual(line[:11], "20333444559")
        self.assertEqual(line[11:41], "PEREZ JUAN MANUEL".ljust(30, " "))
        self.assertEqual(field_slice(line, "Remuneración total"), "   128457,28")
        self.assertEqual(field_slice(line, "Remuneración imponible 1"), "   100000,00")
        self.assertEqual(field_slice(line, "SAC"), "     5000,50")

    def test_solo_sueldo(self):
        sueldo = build_line([
            (4, "20333444559"),
            (42, "80000.00"),
            (178, "LOPEZ MARIA"),
        ]) + "\n"

        content = form931.process(sueldo, None, None)
        line = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(len(line), 499)
        # Sin aguinaldo: SAC usa defaultValue "0.00" → "        0,00"
        self.assertEqual(field_slice(line, "SAC"), "        0,00")

    def test_tope_cero(self):
        sueldo = build_line([
            (4, "20333444559"),
            (42, "999999.99"),
            (178, "GARCIA ANA"),
        ]) + "\n"

        content = form931.process(sueldo, None, "0")
        line = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(field_slice(line, "Remuneración imponible 1"), "        0,00")

    def test_sin_archivo_aguinaldo_ignora_sac(self):
        sueldo = build_line([
            (4, "20333444559"),
            (42, "70000.00"),
            (178, "DIAZ PEDRO"),
        ]) + "\n"
        # aguinaldo sin CUIL coincidente: la línea queda sin tocar SAC
        aguinaldo = build_line([(4, "99999999999"), (42, "1000.00")], 100) + "\n"

        content = form931.process(sueldo, aguinaldo, None)
        line = content.decode("ascii").split("\r\n")[0]
        self.assertEqual(field_slice(line, "SAC"), "        0,00")
        self.assertEqual(field_slice(line, "Remuneración total"), "    70000,00")
