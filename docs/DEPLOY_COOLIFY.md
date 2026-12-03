# 🚀 Despliegue en Coolify — Aplicativos Municipalidad (Django)

Despliega la aplicación Django con control de usuarios en el Coolify municipal.

## Topología

| Elemento | Valor |
|---|---|
| Repositorio | `https://github.com/GaboTis/aplicativos-django.git` |
| Coolify | `http://10.12.0.247:8000` |
| Compose para Coolify | `/docker-compose.coolify.yml` |
| Puerto de la app | `8000` interno → host `8010` (el 8000 lo usa la UI de Coolify) |
| SQL Server (módulo CAS) | `10.10.0.6:1433` — el host Coolify debe alcanzarlo |
| Volúmenes | `appdata` (SQLite: usuarios/auditoría), `applogs` (logs de no-coincidencia) |

## 1. Crear el recurso en Coolify

1. Coolify → **+ New → Resource → Docker Compose**
2. **Repository**: `https://github.com/GaboTis/aplicativos-django.git`
3. **Branch**: `main`
4. **Compose File Location**: `/docker-compose.coolify.yml`
5. **Build Pack**: `docker-compose`
6. Puerto: la app escucha en **8000** (interno). Se publica en el host como
   `APP_PORT=8010` (el 8000 del host lo ocupa la UI de Coolify), o se apunta
   un dominio con el proxy de Coolify al puerto 8000.

## 2. Variables de entorno (pestaña Environment Variables)

| Variable | Valor | Notas |
|---|---|---|
| `SECRET_KEY` | `python -c "import secrets; print(secrets.token_hex(32))"` | sesiones Django |
| `ALLOWED_HOSTS` | `*` (o el dominio final) | |
| `DB_HOST` | `10.10.0.6` | SQL Server de liquidación |
| `DB_PORT` | `1433` | |
| `DB_NAME` | `liquidacion` | |
| `DB_USER` | `sa` | |
| `DB_PASSWORD` | clave del SQL Server | |
| `DB_ENCRYPT` | `no` | SQL Server antiguo (TLS 1.0); `yes` si soporta TLS 1.2 |
| `ADMIN_USUARIO` | `admin` | admin inicial automático |
| `ADMIN_PASSWORD` | clave del admin | se crea solo si la base está vacía |

## 3. Deploy y primeros pasos

1. Clic **Deploy** (el primer build instala ODBC + pip, tarda unos minutos).
2. Healthcheck de Coolify: `GET /healthz` → `{"status": "ok"}`.
3. Abrir la app → login con `ADMIN_USUARIO`/`ADMIN_PASSWORD`.
4. **Control de usuarios** en `/admin/`:
   - crear usuarios para el personal;
   - asignar grupos según módulos: `modulo_931`, `modulo_cas`, `modulo_cas2`, `modulo_obra_social`.
   - El inicio muestra solo los módulos del grupo de cada usuario; cada generación queda auditada.

## 4. Actualizar la app

Push a `main` → en Coolify **Redeploy** (o auto-deploy por webhook). Los volúmenes
`appdata` y `applogs` conservan usuarios y logs entre deploys.
