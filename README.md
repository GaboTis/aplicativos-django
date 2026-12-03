# Aplicativos Municipalidad de Rawson (Django)

Herramienta web para generar los archivos de intercambio de liquidación de haberes
de la Municipalidad de Rawson, con control de usuarios y auditoría.

- **AFIP 931**: formulario 931 desde archivos de sueldo y aguinaldo (con límite opcional).
- **CAS — Informe**: cruza la nómina de Rosa con SQL Server `liquidacion` (PEE).
  Requiere que el servidor donde corre la app alcance `10.10.0.6:1433`
  (ver [docs/DEPLOY_COOLIFY.md](docs/DEPLOY_COOLIFY.md)).
- **CAS — Descuentos**: cruza archivo CAS con préstamos descontados (ADP).
- **Obra Social**: cruza archivo CDS con órdenes descontadas (ADS).

## Stack

- **Backend**: Python 3.12 · Django 6 · Gunicorn
- **Base**: SQLite (usuarios y auditoría) + SQL Server solo lectura (módulo CAS, pyodbc/ODBC 18)
- **Frontend**: plantillas Django + CSS propio minimalista (sin frameworks)

## Control de usuarios

- Login obligatorio para toda la app (excepto `/healthz`).
- **Dos roles, nada más**:
  - **Administrador**: todos los módulos + el módulo **Usuarios** (crear, editar rol, activar/desactivar, restablecer contraseña).
  - **Usuario**: los módulos de proceso (931, CAS, CAS2, Obra Social).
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

24 tests: lógica de archivos byte a byte contra la app original (Node), autenticación,
permisos por grupo y endpoints.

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
| `DB_HOST/PORT/NAME/USER/PASSWORD` | SQL Server del módulo CAS | `10.10.0.6:1433/liquidacion` |
| `DB_ENCRYPT` | `no` para SQL Server antiguo (TLS 1.0) | `no` |
| `ADMIN_USUARIO` / `ADMIN_PASSWORD` | Admin inicial (solo si la base está vacía) | - |
| `APP_PORT` | Puerto publicado en el host (compose) | `8010` |
