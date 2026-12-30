"""Módulo CAS (Caja de Acción Social - Informe) — portado de modules/CAS.js.

Cruza la nómina de Rosa con la base SQL Server `liquidacion` y genera el
archivo PEE de ancho fijo. El formato es byte a byte idéntico al original,
incluida la semántica JS (replace de primer punto, == laxo, Date UTC).
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data"
NOMINA_RE = re.compile(r"^\s+([0-9.]+)\s*([^0-9]+)\s+([0-9,.]*)\s+([0-9,.]+)\s*$")

QUERY = """SELECT [nombre_apellido] as 'NOMBRE y APELLIDO'
     ,cbu AS 'CBU'
     ,cuil AS 'CUIL'
     ,legajo AS 'Legajo'
     ,LEFT(sexo,1) AS 'Sexo' 
      ,FORMAT(f_nacimiento, 'yyyy-MM-dd') AS 'Fecha de nacimiento'
    ,telefono AS 'Teléfono'
    ,FORMAT(f_ingreso, 'yyyy-MM-dd') AS 'FECHA DE INGRESO'
  
  FROM [liquidacion].[dbo].[si_personal_datos_generales]
  INNER JOIN [liquidacion].[dbo].[si_personal_banco]
  ON [liquidacion].[dbo].[si_personal_banco].n_documeto = [liquidacion].[dbo].[si_personal_datos_generales].n_documento
  WHERE f_baja is null AND legajo <> 0
  Order by nombre_apellido ASC"""


def parse_db_result(record: dict) -> None:
    """Port de parseDBResult(): muta el registro normalizando los campos."""
    split_name(record)
    record["Antigüedad"] = str(date_calculation(record["FECHA DE INGRESO"])).zfill(2)
    record["Edad"] = str(date_calculation(record["Fecha de nacimiento"])).zfill(3)
    record["Fecha de nacimiento"] = record["Fecha de nacimiento"].replace("-", "")
    record["CUIL"] = str(record["CUIL"]).zfill(11)
    record["Legajo"] = str(record["Legajo"]).zfill(15)


def split_name(record: dict) -> None:
    """Port de splitName(): reparte 'NOMBRE y APELLIDO' en Nombre/Apellido."""
    record["Nombre"] = ""
    record["Apellido"] = ""
    names = record["NOMBRE y APELLIDO"].split(" ")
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
    Años anteriores a 1970 no se pueden convertir a hora local en Windows:
    se devuelven 0 (fechas placeholder como 1900-01-01).
    """
    d = datetime.strptime(date_str[:10], "%Y-%m-%d")
    if d.year < 1970:
        return 0
    d = d.replace(tzinfo=timezone.utc)
    return datetime.now().year - d.astimezone().year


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
    for line in nomina_text.split("\n"):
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

    content = "".join(output_lines).encode("ascii", errors="replace")
    return content, output_filename(), no_match_lines


def output_filename() -> str:
    now = datetime.now()
    return f"PEE{now:%Y%m%d}.txt"
