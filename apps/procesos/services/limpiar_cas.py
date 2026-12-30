"""Módulo Limpiar CAS: convierte el reporte impreso (crudo) en la nómina limpia.

El crudo es el listado de impresora de la CAS: códigos ESC, título municipal,
encabezados repetidos por página, leyendas de columnas y pie con totales.
La salida son SOLO las líneas de nómina (legajo + nombre + asignación + neto),
idénticas a las que consume el módulo CAS para generar el PEE.
"""
import re
from datetime import datetime
from pathlib import Path

from .cas import NOMINA_RE

ESC_C_RE = re.compile(r"\x1bC.")   # ESC C + largo de página (un byte de parámetro)
ESC_RE = re.compile(r"\x1b.")      # resto de secuencias de impresión de 2 bytes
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


def _sin_controles(texto: str) -> str:
    """Quita secuencias de impresión (ESC/P) y caracteres de control."""
    texto = ESC_C_RE.sub("", texto)
    texto = ESC_RE.sub("", texto)
    return CONTROL_RE.sub("", texto)


def limpiar(raw: bytes) -> tuple[bytes, str, dict]:
    """Devuelve (contenido_limpio, nombre_archivo, estadísticas)."""
    texto = _sin_controles(decodificar(raw))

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
    """Vista legible del crudo para mostrarlo en pantalla.

    Quita las secuencias de impresión (ESC) y los caracteres de control, y usa
    los saltos de página como separación entre páginas. El archivo original no
    se modifica: esto es solo la previsualización.
    """
    texto = decodificar(raw).replace("\r\n", "\n").replace("\r", "\n")
    texto = _sin_controles(texto)
    lineas = [linea.rstrip() for linea in texto.split("\n")]
    lineas = [linea for linea in lineas if linea.strip()]
    return "\n".join(lineas) + ("\n" if lineas else "")


def exportar(content: bytes, formato: str, titulo: str = "") -> bytes:
    """Exporta la nómina limpia en txt, docx o pdf."""
    try:
        texto = content.decode("utf-8")
    except UnicodeDecodeError:
        texto = content.decode("latin-1")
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


# ------------------------------------------------------------------ PEE (160 columnas)
def _clave_legajo(legajo_raw: str) -> str:
    """'017'/'2.175' → '17'/'2175' (misma clave que el padrón y la liquidación)."""
    digitos = legajo_raw.replace(".", "", 1)
    try:
        return str(int(digitos))
    except ValueError:
        return digitos


def _personas(nomina_texto: str, liquidacion: dict | None = None):
    """Genera (legajo, nombre, asig_digitos, neto_digitos) por línea de nómina.

    Si hay liquidación (CAS YYMM.xlsx: NETO DE COBRO / ASIG FAM), los importes
    finales salen de ahí (es lo que usa el PEE oficial); si no, del propio crudo.
    """
    liquidacion = liquidacion or {}
    for l in nomina_texto.split("\n"):
        l = l.rstrip("\r")
        m = NOMINA_RE.match(l)
        if not m:
            continue
        clave = _clave_legajo(m.group(1))
        liq = liquidacion.get(clave)
        if liq:
            asig = liq.get("asig") or "0"
            neto = liq.get("neto") or "0"
        else:
            asig = m.group(3).replace(".", "").replace(",", "")
            neto = m.group(4).replace(".", "").replace(",", "")
        yield clave, m.group(2).strip(), asig, neto


def nomina_normalizada(texto: str, liquidacion: dict | None = None) -> str:
    """Nómina con montos solo dígitos y ordenada por nombre (como el PEE oficial)."""
    personas = sorted(_personas(texto, liquidacion), key=lambda p: (p[1], p[0]))
    lineas = [f"   {clave} {nombre} {asig} {neto}" for clave, nombre, asig, neto in personas]
    return "\n".join(lineas) + ("\n" if lineas else "")


def generar_pee(nomina_texto: str, records: list[dict],
                liquidacion: dict | None = None) -> tuple[bytes, str, list[str]]:
    """PEE completo: nómina limpia + padrón (misma maquinaria que el módulo CAS)."""
    from .cas import generate

    return generate(nomina_normalizada(nomina_texto, liquidacion), records)


def generar_pee_sin_padron(nomina_texto: str, liquidacion: dict | None = None) -> bytes:
    """PEE con los campos del padrón vacíos (defaults del template) cuando no hay padrón."""
    import json

    from .cas import split_name

    template = json.loads((Path(__file__).resolve().parent.parent.parent.parent /
                           "data" / "CAS.json").read_text(encoding="utf-8"))
    salida = []
    for clave, nombre, asig, neto in _personas(nomina_texto, liquidacion):
        record = {"NOMBRE y APELLIDO": nombre, "CBU": "", "CUIL": "",
                  "Sexo": " ", "Teléfono": "", "FECHA DE INGRESO": "1900-01-01",
                  "Fecha de nacimiento": "00000000", "Edad": "000", "Antigüedad": "00"}
        split_name(record)  # reparte el nombre en Apellido/Nombre con padding 30
        merged = {**record, "Legajo": clave,
                  "Sueldo Neto": neto, "Asignación Familiar": asig}
        out = []
        for campo in template:
            val = str(merged.get(campo["name"]) or campo.get("defaultValue") or "")
            if campo["name"] not in ("Sueldo Neto", "Asignación Familiar"):
                val = val.replace(",", "")
            val = val[: campo["length"]]
            if campo.get("padding"):
                val = val.rjust(campo["length"], campo["fill"]) if campo["padding"] == "Start" \
                    else val.ljust(campo["length"], campo["fill"])
            out.append(val)
        salida.append("".join(out) + "\r\n")
    return "".join(salida).encode("latin-1", errors="replace")
