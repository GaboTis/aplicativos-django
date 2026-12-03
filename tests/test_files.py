"""Tests de CAS2 y Obra Social — byte a byte contra la app original."""
from django.test import SimpleTestCase

from apps.procesos.services import cas2, obra_social


class Cas2Tests(SimpleTestCase):
    def test_filtra_por_legajo(self):
        xdesc = "DNI123456789000000000012345\nDNI987654321000000000099999\n\n"
        desc = "   12.345 PEREZ JUAN        150.000,75\n"

        content = cas2.process(xdesc, desc)
        self.assertEqual(content.decode("utf-8"), "DNI12345678900000000001234500\r\n")


class ObraSocialTests(SimpleTestCase):
    def test_reemplaza_importe(self):
        cds = "DNI123456789000000000012345ABCDEFGHIJ\n"
        ordenes = "   12.345 PEREZ JUAN        150.000,75\n"

        content = obra_social.process(cds, ordenes)
        self.assertEqual(content.decode("utf-8"), "DNI1234567890000000000123450015000075\r\n")

    def test_sin_match_no_sale(self):
        cds = "DNI987654321000000000099999ABCDEFGHIJ\n"
        ordenes = "   12.345 PEREZ JUAN        150.000,75\n"

        content = obra_social.process(cds, ordenes)
        self.assertEqual(content.decode("utf-8"), "")
