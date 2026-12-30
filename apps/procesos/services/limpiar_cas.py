"""Módulo Limpiar CAS: convierte el reporte impreso (crudo) en la nómina limpia.

El crudo es el listado de impresora de la CAS: códigos ESC, título municipal,
encabezados repetidos por página, leyendas de columnas y pie con totales.
La salida son SOLO las líneas de nómina (legajo + nombre + asignación + neto),
idénticas a las que consume el módulo CAS para generar el PEE.
"""
import re
from datetime import datetime

from .cas import NOMINA_RE

ESC_RE = re.compile(r"\x1b.")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")
MES_RE = re.compile(r"CORRESPONDIENTE A:\s*([A-ZÁÉÍÓÚÑÜ]+)\s*(\d{4})")
ENCABEZADO_RE = re.compile(r"MUNICIPALIDAD DE LA CIUDAD DE RAWSON")


def decodificar(raw: bytes) -> str:
    """Prueba codificaciones de reportes DOS/UTF-8 hasta decodificar sin errores."""
    for enc in ("utf-8", "cp850", "cp437", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def limpiar(raw: bytes) -> tuple[bytes, str, dict]:
    """Devuelve (contenido_limpio, nombre_archivo, estadísticas)."""
    texto = CONTROL_RE.sub("", ESC_RE.sub("", decodificar(raw)))

    mes = ""
    m = MES_RE.search(texto)
    if m:
        mes = f"{m.group(1)} {m.group(2)}"

    registros: list[str] = []
    descartadas = 0
    paginas = 0
    for linea in texto.split("\n"):
        l = linea.rstrip("\r")
        if not l.strip():
            continue
        if ENCABEZADO_RE.search(l):
            paginas += 1
            descartadas += 1
            continue
        if NOMINA_RE.match(l):
            registros.append(l + "\r\n")
        else:
            descartadas += 1

    stats = {
        "lineas_crudas": texto.count("\n") + 1,
        "registros": len(registros),
        "descartadas": descartadas,
        "paginas": paginas,
        "mes": mes or "sin detectar",
    }
    contenido = "".join(registros).encode("utf-8")
    return contenido, output_filename(mes), stats


def output_filename(mes: str = "") -> str:
    """CAS_JUNIO2026_limpia.txt (o con fecha si no se detecta el mes)."""
    base = re.sub(r"\s+", "", mes) if mes else datetime.now().strftime("%Y%m%d")
    return f"CAS_{base}_limpia.txt"


def crudo_visible(raw: bytes) -> str:
    """Texto del crudo listo para previsualizar (controles marcados, sin romper el layout)."""
    texto = decodificar(raw)
    return texto.replace("\x1b", "¶").replace("\x0c", "␌\n")


def exportar(content: bytes, formato: str, titulo: str = "") -> bytes:
    """Exporta la nómina limpia en txt, docx o pdf."""
    texto = content.decode("utf-8")
    if formato == "txt":
        return content
    if formato == "docx":
        return _exportar_docx(texto, titulo)
    if formato == "pdf":
        return _exportar_pdf(texto, titulo)
    raise ValueError(f"Formato no soportado: {formato}")


def _exportar_docx(texto: str, titulo: str) -> bytes:
    import io

    from docx import Document

    doc = Document()
    doc.add_heading(titulo or "CAS — Nómina limpia", level=1)
    for linea in texto.split("\r\n"):
        if linea:
            doc.add_paragraph(linea)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _exportar_pdf(texto: str, titulo: str) -> bytes:
    import io

    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import (Paragraph, Preformatted, SimpleDocTemplate,
                                    Spacer)

    buf = io.BytesIO()
    estilos = getSampleStyleSheet()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=30, rightMargin=30,
                            topMargin=30, bottomMargin=30, title=titulo or "CAS")
    historia = [
        Paragraph(titulo or "CAS — Nómina limpia", estilos["Title"]),
        Spacer(1, 12),
        Preformatted(texto, estilos["Code"]),
    ]
    doc.build(historia)
    return buf.getvalue()


def nombre_para(formato: str, nombre_txt: str) -> str:
    """Cambia la extensión del nombre base según el formato de exportación."""
    base = nombre_txt[:-4] if nombre_txt.lower().endswith(".txt") else nombre_txt
    return f"{base}.{formato}"
