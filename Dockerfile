# ════════════════════════════════════════════════════════════════════
# Aplicativos Municipalidad — Dockerfile (producción / Coolify)
# Python 3.12 + Django 6 + Gunicorn + ODBC Driver 18 (SQL Server, módulo CAS)
# ════════════════════════════════════════════════════════════════════

FROM python:3.12-slim-bookworm

LABEL maintainer="Municipalidad de Rawson"
LABEL description="Generación de archivos de liquidación (931, CAS, CAS2, Obra Social)"

# ── Dependencias del sistema: ODBC Driver 18 para SQL Server ──
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gnupg2 \
    unixodbc \
    unixodbc-dev \
    && mkdir -p /etc/apt/keyrings \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /etc/apt/keyrings/microsoft.gpg \
    && echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/microsoft.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV TZ=America/Argentina/San_Juan
ENV PYTHONUNBUFFERED=1

# ── Entrada: migraciones + admin inicial + estáticos + gunicorn ──
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=5 \
    CMD curl -fsS http://localhost:8000/healthz || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", \
     "--timeout", "120", "--graceful-timeout", "60", "--access-logfile", "-", "config.wsgi:application"]
