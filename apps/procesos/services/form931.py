"""Módulo 931 (AFIP) — portado de modules/931.js.

Genera el archivo de ancho fijo del formulario 931 a partir de los archivos
de sueldo y aguinaldo (Rosa) + un límite (tope) opcional.

El formato de salida es byte a byte idéntico a la aplicación original
(semántica JS replicada: isNaN/parseFloat/toString/== laxo/padStart/padEnd).
"""
import json
import math
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent / "data"

SUELDO_SPEC = [
    {"name": "CUIL", "offset": 4, "length": 11},
    {"name": "Apellido y Nombre", "offset": 178, "length": 30},
    {
        "name": [
            "Sueldo + adicionales",
            "Remuneración total",
            "Remuneración imponible 1",
            "Remuneración imponible 2",
            "Remuneración imponible 3",
            "Remuneración imponible 4",
            "Remuneración imponible 5",
            "Remuneración imponible 9",
            "Rem. Dto. 788/05 / Remuneración 8",
        ],
        "offset": 42,
        "length": 9,
    },
]

AGUINALDO_SPEC = [
    {"name": "CUIL", "offset": 4, "length": 11},
    {"name": "SAC", "offset": 42, "length": 9},
]


def _js_is_number(value) -> bool:
    """Equivalente a !isNaN(value) de JS (Number(value) no es NaN)."""
    if isinstance(value, (int, float)):
        return not math.isnan(float(value))
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def _js_to_number(value):
    """Equivalente a parseFloat() de JS (NaN si no se puede)."""
    if isinstance(value, (int, float)):
        return float(value)
    if value is None:
        return math.nan
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def _js_to_string(value) -> str:
    """Equivalente a (numero).toString() de JS: 1.0 → '1', 1.5 → '1.5'."""
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, int):
        return str(value)
    return str(value)


def _js_loose_eq(a, b) -> bool:
    """Equivalente al == laxo de JS para los casos que llegan a la rama numérica."""
    if b is None:
        return a is None
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return _js_to_string(a) == _js_to_string(b)


def parse_input_file(content: str, spec: list) -> list[dict] | None:
    """Port de parseInputFile(): líneas → campos por offset/longitud."""
    if content is None:
        return None
    out = []
    for line in content.split("\n"):
        record = {}
        for obj in spec:
            val = line[obj["offset"]: obj["offset"] + obj["length"]].strip()
            # JS: if (!isNaN(val) && val.includes(".")) val = parseFloat(val)
            if _js_is_number(val) and "." in val:
                val = float(val)
            if isinstance(obj["name"], list):
                for n in obj["name"]:
                    record[n] = val
            else:
                record[obj["name"]] = val
        out.append(record)
    return out


def process(sueldo_text: str, aguinaldo_text: str | None, tope: str | None) -> bytes:
    """Port de process() de modules/931.js."""
    tope_num = _js_to_number(tope)  # parseFloat: None/"" → NaN → sin tope

    sueldo_data = parse_input_file(sueldo_text, SUELDO_SPEC)
    aguinaldo_data = parse_input_file(aguinaldo_text, AGUINALDO_SPEC)

    for s in sueldo_data:
        total = s["Remuneración total"]
        if aguinaldo_data:
            target = next((f for f in aguinaldo_data if f["CUIL"] == s["CUIL"]), None)
            if not target:
                continue
            s["SAC"] = target["SAC"]
            # JS: sum += target["SAC"] — string + número concatena
            if isinstance(total, str) or isinstance(target["SAC"], str):
                total = f"{total}{target['SAC']}"
            else:
                total = total + target["SAC"]

        for prop in list(s.keys()):
            if "Remunera" in prop:
                s[prop] = total
            if prop in ("Remuneración imponible 1", "Remuneración imponible 4", "Remuneración imponible 5"):
                # JS: s[prop] > tope ? tope : s[prop] — NaN nunca cumple >
                cur = _js_to_number(s[prop])
                if not math.isnan(tope_num) and not math.isnan(cur) and cur > tope_num:
                    s[prop] = tope_num

    return generate_output_file(sueldo_data)


def generate_output_file(data: list[dict]) -> bytes:
    template = json.loads((DATA_DIR / "931.json").read_text(encoding="utf-8"))
    lines = []
    for d in data:
        line = ""
        for field in template:
            value = d.get(field["name"]) or field.get("defaultValue")
            if not value:
                continue  # JS: if (!value) return — campo salteado
            default = field.get("defaultValue")
            if not _js_is_number(value):
                # isNaN(value) → padEnd
                value = _js_to_string(value).ljust(field["length"], " ")
            else:
                # rama numérica
                if not _js_loose_eq(value, default):
                    value = f"{float(value):.2f}" if field["length"] in (9, 12) else _js_to_string(value)
                else:
                    value = _js_to_string(value)
                value = value.rjust(field["length"], " ")
                value = value.replace(".", ",", 1)
            line += value
        lines.append(line)
    return ("\r\n".join(lines) + "\r\n").encode("ascii", errors="replace")


def output_filename() -> str:
    now = datetime.now()
    return f"931-{now:%Y%m%d}.txt"
