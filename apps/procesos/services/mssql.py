"""Conexión SQL Server (solo lectura) para el módulo CAS."""
import logging
import time

from django.conf import settings

import pyodbc

logger = logging.getLogger(__name__)


def build_connection_string() -> str:
    cfg = settings.MSSQL
    return (
        f"DRIVER={{{cfg['driver']}}};"
        f"SERVER={cfg['server']},{cfg['port']};"
        f"DATABASE={cfg['database']};"
        f"UID={cfg['user']};PWD={cfg['password']};"
        f"Encrypt={cfg['encrypt']};"
        "TrustServerCertificate=yes;"
        "ApplicationIntent=READONLY;"
    )


def _timeout() -> int:
    """Timeout de login en segundos (configurable; corto para no colgar la web)."""
    try:
        return int(settings.MSSQL.get("timeout", 6))
    except (TypeError, ValueError):
        return 6


def fetch_records(query: str) -> list[dict]:
    """Ejecuta un SELECT de solo lectura. Falla rápido (≤ ~2× timeout) con
    reintento único: si SQL Server no responde, no se cuelga el pedido web."""
    intentos = 2
    ultimo_error = None
    for intento in range(1, intentos + 1):
        conn = None
        try:
            conn = pyodbc.connect(build_connection_string(), timeout=_timeout())
            cursor = conn.cursor()
            cursor.execute(query)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
        except pyodbc.Error as exc:
            ultimo_error = exc
            logger.warning("MSSQL intento %d/%d fallido: %s", intento, intentos, exc)
            if intento < intentos:
                time.sleep(1)
        finally:
            if conn is not None:
                conn.close()
    raise ConnectionError(
        f"No se pudo consultar SQL Server ({settings.MSSQL['server']}:"
        f"{settings.MSSQL['port']}) tras {intentos} intentos: {ultimo_error}. "
        "Verificar la ruta de red desde el host Coolify (docs/DEPLOY_COOLIFY.md)."
    ) from ultimo_error
