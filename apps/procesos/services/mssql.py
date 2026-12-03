"""Conexión SQL Server (solo lectura) para el módulo CAS."""
from django.conf import settings

import pyodbc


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


def fetch_records(query: str) -> list[dict]:
    """Ejecuta un SELECT de solo lectura y devuelve lista de dicts."""
    conn = pyodbc.connect(build_connection_string(), timeout=30)
    try:
        cursor = conn.cursor()
        cursor.execute(query)
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]
    finally:
        conn.close()
