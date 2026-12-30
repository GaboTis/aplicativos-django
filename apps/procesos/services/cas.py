"""Módulo CAS (Caja de Acción Social - Informe) — portado de modules/CAS.js.

Cruza la nómina de Rosa con la base SQL Server configurada (DB_NAME, por
defecto APLICATIVO) y genera el archivo PEE de ancho fijo. El formato es byte a
byte idéntico al original, incluida la semántica JS (replace de primer punto,
== laxo, Date UTC) y la escritura en latin-1 (Node escribía con encoding
'ascii', que conserva el byte de cada carácter).
"""
import json
import re
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data"
NOMINA_RE = re.compile(r"^\s+([0-9.]+)\s*([^0-9]+)\s+([0-9,.]*)\s+([0-9,.]+)\s*$")

QUERY = """SELECT [nombre_apellido] as 'NOMBRE y APELLIDO'
      ,d.apellido AS 'Apellido'
      ,d.nombre AS 'Nombre'
      ,b.cbu AS 'CBU'
      ,b.cuil AS 'CUIL'
      ,d.legajo AS 'Legajo'
      ,LEFT(d.sexo,1) AS 'Sexo' 
      ,FORMAT(d.f_nacimiento, 'yyyy-MM-dd') AS 'Fecha de nacimiento'
      ,d.telefono AS 'Teléfono'
      ,FORMAT(d.f_ingreso, 'yyyy-MM-dd') AS 'FECHA DE INGRESO'
  FROM [dbo].[si_personal_datos_generales] AS d
  INNER JOIN [dbo].[si_personal_banco] AS b
          ON b.n_documeto = d.n_documento
  WHERE d.f_baja IS NULL AND d.legajo <> 0
  ORDER BY d.nombre_apellido ASC"""


def parse_db_result(record: dict) -> None:
    """Port de parseDBResult(): muta el registro normalizando los campos."""
    split_name(record)
    ingreso = str(record.get("FECHA DE INGRESO") or "")
    if not ingreso or ingreso[:4] in ("1900", "0000", "0001"):
        record["Antigüedad"] = "00"
    else:
        record["Antigüedad"] = str(date_calculation(ingreso)).zfill(2)
    fecha_nac = str(record.get("Fecha de nacimiento") or "")
    if not fecha_nac or fecha_nac[:4] in ("1900", "0000", "0001"):
        # Fecha desconocida (padrón 00000000 → 1900-01-01): el PEE oficial escribe ceros.
        record["Edad"] = "000"
        record["Fecha de nacimiento"] = "00000000"
    else:
        record["Edad"] = str(date_calculation(fecha_nac)).zfill(3)
        record["Fecha de nacimiento"] = fecha_nac.replace("-", "")
    record["CUIL"] = str(record["CUIL"]).strip().zfill(11)
    # El PEE oficial alinea el legajo a la izquierda con espacios (lo hace el template).
    record["Legajo"] = str(record["Legajo"]).strip()


def split_name(record: dict) -> None:
    """Reparte el nombre en Apellido/Nombre (30 caracteres cada uno).

    Si el registro ya trae Apellido y Nombre (columnas del padrón / de la base),
    se respetan. Si no, se reparte 'NOMBRE y APELLIDO' por la mitad, como la app
    original (port de splitName()).
    """
    apellido = str(record.get("Apellido") or "").strip()
    nombre = str(record.get("Nombre") or "").strip()
    if apellido and nombre:
        record["Apellido"] = apellido.ljust(30, " ")
        record["Nombre"] = nombre.ljust(30, " ")
        return
    record["Nombre"] = ""
    record["Apellido"] = ""
    names = str(record.get("NOMBRE y APELLIDO") or "").split(" ")
    half = -(-len(names) // 2)  # Math.ceil
    for i, name in enumerate(names):
        if i < len(names) - half:
            record["Apellido"] += name + " "
        else:
            record["Nombre"] += name + " "
    record["Nombre"] = record["Nombre"].strip().ljust(30, " ")
    record["Apellido"] = record["Apellido"].strip().ljust(30, " ")


def date_calculation(date_str: str) -> int:
    """Port de dateCalculation(): diferencia de años.

    JS: new Date('yyyy-MM-dd') es UTC → getFullYear() en hora local.
    Con offset negativo (Argentina, UTC-3), el 1° de enero UTC cae el 31/12 del
    año anterior. Se replica sin astimezone() para no fallar con fechas
    anteriores a 1970 en Windows.
    """
    d = datetime.strptime(date_str[:10], "%Y-%m-%d")
    offset = datetime.now().astimezone().utcoffset()
    if d.month == 1 and d.day == 1 and offset is not None and offset.total_seconds() < 0 and d.year > 1:
        d = d.replace(year=d.year - 1)
    return datetime.now().year - d.year


def _js_strip_first_dot(value: str) -> str:
    """Port de .replace('.', '') de JS (solo la primera ocurrencia)."""
    return value.replace(".", "", 1)


def _persona_from_line(line: str) -> dict | None:
    match = NOMINA_RE.match(line)
    if not match:
        return None
    return {
        "Legajo": _js_strip_first_dot(match.group(1)).strip(),
        "Asignación Familiar": _js_strip_first_dot(match.group(3)).strip(),
        "Sueldo Neto": _js_strip_first_dot(match.group(4)).strip(),
    }


def _legajo_matches(db_value, persona_legajo: str) -> bool:
    """Port de f['Legajo'] == persona.Legajo (== laxo de JS)."""
    try:
        return float(db_value) == float(persona_legajo)
    except (TypeError, ValueError):
        return False


def generate(nomina_text: str, db_records: list[dict]) -> tuple[bytes, str, list[str]]:
    """Genera el archivo PEE y devuelve (contenido, nombre, líneas sin match)."""
    cas_template = json.loads((DATA_DIR / "CAS.json").read_text(encoding="utf-8"))

    output_lines = []
    no_match_lines = []
    for line in re.split(r"\r\n|\r|\n", nomina_text):
        persona = _persona_from_line(line)
        if persona is None:
            continue
        matching = next((f for f in db_records if _legajo_matches(f.get("Legajo"), persona["Legajo"])), None)
        if matching is None:
            no_match_lines.append(line)
            continue
        parse_db_result(matching)
        merged = {**persona, **matching}
        out = []
        for m in cas_template:
            val = str(merged.get(m["name"]) or m.get("defaultValue") or "").replace(",", "")
            val = val[: m["length"]]
            if m.get("padding"):
                val = val.rjust(m["length"], m["fill"]) if m["padding"] == "Start" else val.ljust(m["length"], m["fill"])
            out.append(val)
        output_lines.append("".join(out) + "\r\n")

    # Node escribía con encoding 'ascii', que conserva el byte bajo (latin-1):
    # las Ñ/Ü salen como 0xD1/0xDC, igual que en los PEE oficiales.
    content = "".join(output_lines).encode("latin-1", errors="replace")
    return content, output_filename(), no_match_lines


def output_filename() -> str:
    now = datetime.now()
    return f"PEE{now:%Y%m%d}.txt"
