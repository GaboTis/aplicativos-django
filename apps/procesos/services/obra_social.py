"""Módulo Obra Social — portado de modules/obra-social.js.

Reemplaza el importe en las líneas del CDS cuyo legajo coincide con el archivo
de órdenes descontadas (Rosa) y genera el archivo ADS.
"""
import re
from datetime import datetime

XDESC_RE = re.compile(r"DNI\d{9}(\d{15})")
DESC_RE = re.compile(r"^\s+([0-9.]+)\s*([^0-9]+)\s+([0-9,.]+)\s*$")
STRIP_ZEROS_RE = re.compile(r"(0*)([1-9]\d*)")


def _strip_zeros(value: str) -> str:
    """Port de .replace(/(0*)([1-9]{1}\d*)/, '$2') de JS (primer match)."""
    return STRIP_ZEROS_RE.sub(r"\2", value, count=1)


def process(xdesc_text: str, desc_text: str) -> bytes:
    """Port de process() de modules/obra-social.js."""
    xdesc_lines = xdesc_text.split("\n")

    output_lines = []
    for line in desc_text.split("\n"):
        dm = DESC_RE.match(line)
        if not dm:
            continue
        legajo = _strip_zeros(dm.group(1)).replace(".", "")
        importe = re.sub(r"[.,]", "", _strip_zeros(dm.group(3)))

        for i, xl in enumerate(xdesc_lines):
            xmatch = XDESC_RE.search(xl)
            if not xmatch:
                continue
            xlegajo = _strip_zeros(xmatch.group(1))
            if xlegajo != legajo:
                continue
            clean = re.sub(r"[\n\r]+", "", xl.strip())
            output_lines.append(clean[:-10] + importe.zfill(10) + "\r\n")
            xdesc_lines.pop(i)  # JS: xdescLines.splice(i, 1)
            break

    return "".join(output_lines).encode("utf-8")


def output_filename() -> str:
    now = datetime.now()
    return f"ADS{now:%Y%m%d}.txt"
