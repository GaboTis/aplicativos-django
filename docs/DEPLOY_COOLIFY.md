# 🚀 Despliegue en Coolify — Aplicativos Municipalidad (Django)

Despliega la aplicación Django con control de usuarios en el Coolify municipal.

## Topología

| Elemento | Valor |
|---|---|
| Repositorio | `https://github.com/GaboTis/aplicativos-django.git` |
| Coolify | `http://10.12.0.247:8000` |
| Compose para Coolify | `/docker-compose.coolify.yml` |
| Puerto de la app | `8000` interno → host `8010` (el 8000 lo usa la UI de Coolify) |
| Dominio | `https://aplicativo.municipioderawson.gob.ar` (proxy Traefik → servicio `web`:8000) |
| SQL Server (módulo CAS) | **`10.12.0.252:1433`**, base `APLICATIVO` → ver [`SQL_SERVIDOR_2022.md`](SQL_SERVIDOR_2022.md) |
| SQL Server anterior | `10.10.0.6:1433` — no alcanzable desde Coolify (ver más abajo) |
| Volúmenes | `appdata` (SQLite: usuarios/auditoría), `applogs` (logs de no-coincidencia) |

## ⚠️ Módulo CAS: SQL Server 2022 (servidor nuevo)

El camino nuevo es un **SQL Server 2022** (`10.12.0.252:1433`) con la base
`APLICATIVO`. Se crea con
[`docs/sql/crear_bd_aplicativo_mssql2022.sql`](sql/crear_bd_aplicativo_mssql2022.sql)
y se configura con las variables `DB_*` (ver la guía paso a paso en
[`SQL_SERVIDOR_2022.md`](SQL_SERVIDOR_2022.md)):

- El script crea la base, las tablas `si_personal_datos_generales` (con
  `apellido`/`nombre` opcionales) y `si_personal_banco`, y el login de solo
  lectura `aplicativos_ro`.
- La app se conecta con `DB_ENCRYPT=yes` (TLS 1.2) usando el driver ODBC 18 que
  ya está en la imagen.
- **Limpiar CAS** (`/limpiar-cas/`) no usa SQL: procesa Excel subidos. SQL
  Server solo lo necesita **CAS — Informe** (`/cas/`).

### Historial: el servidor anterior (`10.10.0.6`)

El módulo **CAS — Informe** consulta la base `liquidacion` en el SQL Server
**`10.10.0.6:1433`** (credenciales originales `sa`). Verificado en producción:

- `10.10.0.6` **no es alcanzable** desde el host Coolify (`10.12.0.247`) — el login
  de ODBC expira (`Login timeout expired`).
- `10.12.0.252` (SIGAP/ZkTime) sí es alcanzable pero **no contiene** la base
  `liquidacion` ni las tablas `si_personal_datos_generales`/`si_personal_banco`.

**Solución**: agregar una ruta entre el segmento `10.12.0.0/16` (Coolify) y
`10.10.0.0/16` en el router municipal (MikroTik), p. ej.:

```routeros
# Ruta estática hacia la red 10.10.0.0/16 vía el gateway interno correspondiente
/ip route add dst-address=10.10.0.0/16 gateway=<gateway-municipal> comment="Coolify -> liquidacion 10.10.0.6"
```

Sin esa ruta, los módulos **931, CAS2, Obra Social y Limpiar CAS funcionan
completos**; solo el informe CAS queda a la espera de conectividad. Con el
servidor SQL 2022 nuevo (alcanzable desde Coolify) el módulo CAS vuelve a
funcionar sin depender de esa ruta.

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
| `DB_HOST` | `10.12.0.252` | SQL Server 2022 (ver [`SQL_SERVIDOR_2022.md`](SQL_SERVIDOR_2022.md)) |
| `DB_PORT` | `1433` | |
| `DB_NAME` | `APLICATIVO` | |
| `DB_USER` | `aplicativos_ro` | login de solo lectura que crea el script |
| `DB_PASSWORD` | clave de `aplicativos_ro` | la definida en el script SQL |
| `DB_ENCRYPT` | `yes` | SQL Server 2022 (TLS 1.2); `no` solo para el servidor viejo |
| `DB_TIMEOUT` | `6` | segundos; timeout corto de login |
| `ADMIN_USUARIO` | `admin` | admin inicial automático |
| `ADMIN_PASSWORD` | clave del admin | se crea solo si la base está vacía |

## 3. Deploy y primeros pasos

1. Clic **Deploy** (el primer build instala ODBC + pip, tarda unos minutos).
2. Healthcheck de Coolify: `GET /healthz` → `{"status": "ok"}`.
3. Abrir la app → login con `ADMIN_USUARIO`/`ADMIN_PASSWORD`.
4. **Control de usuarios** desde el menú **Usuarios** (solo administradores):
   - crear usuarios y asignar **uno de dos roles**: `Usuario` (módulos de proceso)
     o `Administrador` (todo + gestión de usuarios);
   - editar rol, activar/desactivar y restablecer contraseña.
   - El inicio muestra solo los módulos del rol de cada usuario; cada generación
     queda auditada.

## 4. Actualizar la app

Push a `main` → en Coolify **Redeploy** (o auto-deploy por webhook). Los volúmenes
`appdata` y `applogs` conservan usuarios y logs entre deploys.
