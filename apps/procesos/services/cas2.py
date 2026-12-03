"""Módulo CAS2 (Descuentos) — portado de modules/CAS2.js.

Filtra las líneas del archivo de la CAS que tienen legajo coincidente con el
archivo de préstamos descontados (Rosa) y genera el archivo ADP.
"""
import re
from datetime import datetime

XDESC_RE = re.compile(r"(DNI|LE\s|CI\s|LC\s)\d{9}(\d{15})")
DESC_RE = re.compile(r"^\s+([0-9.]+)\s*([^0-9]+)\s+([0-9,.]+)\s*$")
STRIP_ZEROS_RE = re.compile(r"(0*)([1-9]\d*)")


def _strip_zeros(value: str) -> str:
    """Port de .replace(/(0*)([1-9]{1}\d*)/, '$2') de JS (primer match)."""
    return STRIP_ZEROS_RE.sub(r"\2", value, count=1)


def process(xdesc_text: str, desc_text: str) -> bytes:
    """Port de process() de modules/CAS2.js."""
    xdesc_lines = xdesc_text.split("\n")
    desc_lines = desc_text.split("\n")

    output_lines = []
    for xline in xdesc_lines:
        xmatch = XDESC_RE.search(xline)
        if not xmatch:
            continue
        xlegajo = _strip_zeros(xmatch.group(2))

        result = None
        for line in desc_lines:
            dm = DESC_RE.match(line)
            if not dm:
                continue
            legajo = _strip_zeros(dm.group(1)).replace(".", "")
            try:
                if int(legajo) == int(xlegajo):
                    result = line
                    break
            except ValueError:
                continue

        if result:
            clean = re.sub(r"[\n\r]+", "", xline.strip())
            output_lines.append(clean + "00\r\n")

    return "".join(output_lines).encode("utf-8")


def output_filename() -> str:
    now = datetime.now()
    return f"ADP{now:%Y%m%d}.txt"
