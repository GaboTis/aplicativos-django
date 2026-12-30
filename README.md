# Aplicativos Municipalidad de Rawson (Django)

Herramienta web para generar los archivos de intercambio de liquidación de haberes
de la Municipalidad de Rawson, con control de usuarios y auditoría.

- **AFIP 931**: formulario 931 desde archivos de sueldo y aguinaldo (con límite opcional).
- **CAS — Informe**: cruza la nómina de Rosa con SQL Server `APLICATIVO` (PEE).
  Usa el SQL Server 2022 (`10.12.0.252:1433`); la base se crea con
  [`docs/sql/crear_bd_aplicativo_mssql2022.sql`](docs/sql/crear_bd_aplicativo_mssql2022.sql)
  (ver [docs/SQL_SERVIDOR_2022.md](docs/SQL_SERVIDOR_2022.md)).
- **CAS — Limpiar crudo**: limpia el reporte impreso de la CAS, lo cruza con el
  padrón (Excel) y la liquidación mensual, y genera el PEE de 160 columnas con
  vista previa lado a lado y exportación en TXT, Word y PDF. **No usa SQL Server**.
- **CAS — Descuentos**: cruza archivo CAS con préstamos descontados (ADP).
- **Obra Social**: cruza archivo CDS con órdenes descontadas (ADS).

## Stack

- **Backend**: Python 3.12 · Django 6 · Gunicorn
- **Base**: SQLite (usuarios y auditoría) + SQL Server solo lectura (módulo CAS, pyodbc/ODBC 18)
- **Frontend**: plantillas Django + CSS propio (sin frameworks), marca municipal

## Control de usuarios

- Login obligatorio para toda la app (excepto `/healthz`).
- **Dos roles, nada más**:
  - **Administrador**: todos los módulos + el módulo **Usuarios** (crear, editar rol, activar/desactivar, restablecer contraseña).
  - **Usuario**: los módulos de proceso (931, CAS, Limpiar CAS, Descuentos, Obra Social).
- El módulo **Usuarios** se administra desde la propia app (menú superior → Usuarios),
  visible solo para administradores. También sigue disponible el `/admin/` de Django.
- Auditoría: cada archivo generado queda registrado (usuario, módulo, fecha) en la
  tabla `RegistroProceso` y se muestra en el inicio.

## Desarrollo local

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # completar credenciales
python manage.py migrate
python manage.py crear_admin_inicial   # crea admin y grupos (ADMIN_USUARIO/ADMIN_PASSWORD)
python manage.py runserver
```

## Tests

```bash
python manage.py test
```

64 tests: lógica de archivos byte a byte contra la app original (Node), PEE de
160 columnas (validado contra el PEE oficial), autenticación, permisos por grupo,
endpoints y carga de Excel (padrón / liquidación).

## Docker / Coolify

Ver [docs/DEPLOY_COOLIFY.md](docs/DEPLOY_COOLIFY.md).

## Producción

- **URL**: https://aplicativo.municipioderawson.gob.ar
- Deploy: Coolify (recurso Docker Compose `aplicativos`, proyecto "Aplicativos Municipalidad").
- Guía completa: [docs/DEPLOY_COOLIFY.md](docs/DEPLOY_COOLIFY.md).

## Variables de entorno

| Variable | Descripción | Default |
|---|---|---|
| `SECRET_KEY` | Clave Django (obligatoria en producción) | - |
| `DEBUG` | Modo debug | `false` en prod |
| `ALLOWED_HOSTS` | Hosts permitidos (separados por coma) | `*` |
| `DB_HOST/PORT/NAME/USER/PASSWORD` | SQL Server 2022 del módulo CAS (ver [docs/SQL_SERVIDOR_2022.md](docs/SQL_SERVIDOR_2022.md)) | `10.12.0.252:1433/APLICATIVO`, usuario `aplicativos_ro` |
| `DB_ENCRYPT` | `yes` para SQL Server 2022 (TLS 1.2); `no` solo para el servidor viejo | `yes` |
| `DB_TIMEOUT` | Timeout corto de login a SQL Server (segundos) | `6` |
| `ADMIN_USUARIO` / `ADMIN_PASSWORD` | Admin inicial (solo si la base está vacía) | - |
| `APP_PORT` | Puerto publicado en el host (compose) | `8010` |
