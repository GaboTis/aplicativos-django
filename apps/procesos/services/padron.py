"""Padrón de personal (Excel Union todo / PLANILLA PERSONAL) para completar el PEE.

El módulo CAS original completaba el PEE con SQL Server (inaccesible desde Coolify).
Este servicio lee el padrón mensual (xlsx) y devuelve registros con la MISMA forma que
espera `cas.generate` (la unión se hace por legajo y el resto del formato lo arma cas.py).
"""
import io
import re
from datetime import datetime

from openpyxl import load_workbook

CAMPOS = {
    "apellido": ("apellido",),
    "nombre": ("nombre",),
    "cbu": ("cbu",),
    "cuil": ("cuil",),
    "legajo": ("legajo", "lega"),
    "sexo": ("sexo",),
    "fecha_nac": ("fechanac", "fecha_nac", "nacimento", "nacimiento"),
    "telefono": ("telefono",),
    "antiguedad": ("antiguedad", "antig"),
}


def _n(valor) -> str:
    return re.sub(r"[^a-z0-9]", "", (valor or "").lower())


def _num_str(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    texto = str(valor).strip()
    return re.sub(r"[^\d]", "", texto)


def _dinero(valor) -> str:
    """Importe a dígitos conservando centavos ('1048244.10' → '104824410')."""
    if valor is None:
        return ""
    if isinstance(valor, (int, float)):
        return re.sub(r"[^\d]", "", f"{valor:.2f}")
    return re.sub(r"[^\d]", "", str(valor))


def _fecha_iso(valor) -> str:
    """'19591125' → '1959-11-25'; fechas nulas/inválidas → '1900-01-01'."""
    digitos = _num_str(valor)
    if len(digitos) == 8 and digitos != "00000000" and int(digitos[0:4]) > 1900:
        return f"{digitos[0:4]}-{digitos[4:6]}-{digitos[6:8]}"
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d")
    return "1900-01-01"


def _indice(headers, claves):
    for i, h in enumerate(headers):
        if any(clave in h for clave in claves):
            return i
    return None


def leer_liquidacion(xlsx_bytes: bytes) -> tuple[dict, dict]:
    """Lee la liquidación mensual (CAS YYMM.xlsx: LEGAJO, ASIG FAM, NETO DE COBRO).

    Devuelve ({legajo: {"neto": dígitos, "asig": dígitos}}, estadísticas).
    """
    wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    ws = wb.active
    filas = ws.iter_rows(values_only=True)
    try:
        headers = [_n(c) for c in next(filas)]
    except StopIteration:
        wb.close()
        return {}, {"error": "excel vacío"}
    i_legajo = _indice(headers, ("legajo", "lega"))
    i_neto = _indice(headers, ("netodecobro", "neto", "netoacobrar"))
    i_asig = _indice(headers, ("asig",))
    if i_legajo is None or i_neto is None:
        wb.close()
        return {}, {"error": "no se encontraron columnas LEGAJO/NETO DE COBRO"}
    datos, sin_legajo = {}, 0
    for fila in filas:
        legajo = _num_str(fila[i_legajo] if i_legajo is not None else None)
        if not legajo:
            sin_legajo += 1
            continue
        neto = _dinero(fila[i_neto])
        asig = _dinero(fila[i_asig]) if i_asig is not None else ""
        datos[legajo] = {"neto": neto, "asig": asig}
    wb.close()
    return datos, {"registros": len(datos), "sin_legajo": sin_legajo}


def leer_padron(xlsx_bytes: bytes) -> tuple[list[dict], dict]:
    """Devuelve (registros en formato cas.py, estadísticas)."""
    wb = load_workbook(io.BytesIO(xlsx_bytes), read_only=True, data_only=True)
    ws = wb.active
    filas = ws.iter_rows(values_only=True)
    try:
        headers = [_n(c) for c in next(filas)]
    except StopIteration:
        wb.close()
        return [], {"error": "excel vacío"}
    indices = {clave: _indice(headers, sinonimos) for clave, sinonimos in CAMPOS.items()}
    if indices["legajo"] is None or indices["apellido"] is None:
        wb.close()
        return [], {"error": "no se encontraron columnas LEGAJO/APELLIDO"}

    now_year = datetime.now().year
    registros, sin_legajo, sin_cuil, sin_cbu = [], 0, 0, 0
    for fila in filas:
        legajo = _num_str(fila[indices["legajo"]] if indices["legajo"] is not None else None)
        if not legajo:
            sin_legajo += 1
            continue
        apellido = str(fila[indices["apellido"]] or "").strip() if indices["apellido"] is not None else ""
        nombre_col = indices["nombre"] if indices["nombre"] != indices["apellido"] else None
        nombre = str(fila[nombre_col] or "").strip() if nombre_col is not None else ""
        cuil = _num_str(fila[indices["cuil"]]) if indices["cuil"] is not None else ""
        cbu = _num_str(fila[indices["cbu"]]) if indices["cbu"] is not None else ""
        sexo = str(fila[indices["sexo"]] or "").strip().upper()[:1] if indices["sexo"] is not None else " "
        tel = _num_str(fila[indices["telefono"]]) if indices["telefono"] is not None else ""
        antig = _num_str(fila[indices["antiguedad"]]) if indices["antiguedad"] is not None else "0"
        nac = (_fecha_iso(fila[indices["fecha_nac"]]) if indices["fecha_nac"] is not None
               else "1900-01-01")
        if not cuil:
            sin_cuil += 1
        if not cbu:
            sin_cbu += 1
        registro = {
            "NOMBRE y APELLIDO": f"{apellido} {nombre}".strip() or apellido,
            "CBU": cbu,
            "CUIL": cuil,
            "Legajo": legajo,
            "Sexo": sexo,
            "Fecha de nacimiento": nac,
            "Teléfono": tel,
            # Fecha de ingreso aproximada: el padrón trae antigüedad en años.
            # Se usa mitad de año para que el cálculo de años (UTC → hora local)
            # no reste un año en fechas 1° de enero.
            "FECHA DE INGRESO": f"{max(1950, now_year - max(0, int(antig or 0)))}-07-01",
        }
        if apellido and nombre:
            # El Excel trae apellido y nombre separados; se usan tal cual (así el
            # PEE no depende de partir "APELLIDO NOMBRE" por la mitad).
            registro["Apellido"] = apellido
            registro["Nombre"] = nombre
        registros.append(registro)
    wb.close()
    stats = {"registros": len(registros), "sin_legajo": sin_legajo,
             "sin_cuil": sin_cuil, "sin_cbu": sin_cbu}
    return registros, stats
