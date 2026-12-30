# 🗄️ SQL Server 2022 — base `APLICATIVO` para el módulo CAS

Guía de la base que consulta el módulo **CAS — Informe** (`/cas/`). El script es:

[`docs/sql/crear_bd_aplicativo_mssql2022.sql`](sql/crear_bd_aplicativo_mssql2022.sql)

> **Estado actual (dic. 2026):** en `10.12.0.252:1433` la base **`APLICATIVO`**
> está creada y cargada con el padrón `Union todo 2612.xlsx` (1.007 personas
> activas). La app se conecta con el login de solo lectura **`aplicativos_ro`**.
> El módulo **Limpiar CAS** (`/limpiar-cas/`) no usa SQL Server: procesa el
> crudo, el padrón y la liquidación subidos como archivos.

## Qué crea el script

| Objeto | Detalle |
|---|---|
| Base `APLICATIVO` | Solo si no existe (idempotente) |
| `dbo.si_personal_datos_generales` | DNI, nombre y apellido, `apellido`/`nombre` opcionales, legajo, sexo, nacimiento, teléfono, ingreso, baja |
| `dbo.si_personal_banco` | CBU, CUIL y documento (columna `n_documeto`) |
| PK, FK, CHECK e índices | Integridad de datos + índices por legajo, nombre y CUIL |
| Login `aplicativos_ro` | **Solo lectura**, con `SELECT` únicamente sobre las dos tablas |
| Consultas de verificación | Las mismas columnas que usa la app |

### ⚠️ El nombre `n_documeto` se conserva a propósito

La consulta del módulo CAS une las tablas así:

```sql
si_personal_banco.n_documeto = si_personal_datos_generales.n_documento
```

La columna de `si_personal_banco` se llama **`n_documeto`** (sin la segunda `n`)
y **no se debe renombrar**: la app la consulta con ese nombre. En la tabla de
datos generales sí es `n_documento`.

### Nombres: `nombre_apellido` + `apellido`/`nombre`

`si_personal_datos_generales.nombre_apellido` guarda `"APELLIDO NOMBRE..."`
(se usa para ordenar y como respaldo). Las columnas opcionales `apellido` y
`nombre` permiten guardar el apellido y los nombres ya separados (como en el
padrón); si están cargadas, la app las usa tal cual y **no** parte
`nombre_apellido` por la mitad. Si están vacías, se mantiene el
comportamiento original (reparto por mitad).

## 1. Requisitos en el servidor SQL 2022

- **Autenticación mixta** (SQL Server y Windows): la app entra con usuario y
  contraseña (login SQL `aplicativos_ro`). Se habilita en SSMS → servidor →
  *Propiedades* → *Seguridad* → *Modo de autenticación del servidor* →
  *SQL Server y modo de autenticación de Windows*; después reiniciar el servicio.
- **TCP/IP habilitado** en el puerto `1433` (Administrador de configuración de
  SQL Server → *Configuración de red de SQL Server* → *Protocolos*).
- **Firewall**: permitir conexiones TCP 1433 desde el host de Coolify
  (`10.12.0.247`, o la subred `10.12.0.0/16`). Si hay NAT entre redes, publicar
  el puerto y avisar la IP/puerto externos.
- Certificado TLS: la app usa `Encrypt=yes` + `TrustServerCertificate=yes`, así
  que funciona con el certificado autofirmado por defecto. Para un certificado
  válido, quitar `TrustServerCertificate` de `apps/procesos/services/mssql.py`.
- Ejecutar el script con un login administrador (`sysadmin`) o con permisos para
  crear bases y logins.

## 2. Ejecutar el script

1. Abrí [`docs/sql/crear_bd_aplicativo_mssql2022.sql`](sql/crear_bd_aplicativo_mssql2022.sql)
   y **cambiá la clave** del bloque `LOGIN DE LA APP`. Anotá esa clave: va en
   `DB_PASSWORD`.
2. Desde el servidor, con `sqlcmd`:

   ```powershell
   sqlcmd -S 10.12.0.252 -U <admin> -P <clave-admin> -C -i crear_bd_aplicativo_mssql2022.sql
   ```

   (`-C` confía en el certificado del servidor; es lo normal en red interna.)
   También se puede abrir y ejecutar completo desde SSMS.

3. Al final el script muestra las tablas creadas, cuántas personas activas hay
   y una muestra de la consulta que usa la app.
4. Si el login `aplicativos_ro` ya existe, el script **no cambia su clave**. Para
   cambiarla a mano:

   ```sql
   ALTER LOGIN [aplicativos_ro] WITH PASSWORD = N'<clave-nueva>', DEFAULT_DATABASE = [APLICATIVO];
   ```

5. Si querés una prueba rápida con dos personas ficticias, descomentá el bloque
   **6. Datos de prueba** y volvé a ejecutar el script. Borralas después.

## 3. Cargar los datos

El script crea la **estructura**, no importa los datos. Las dos tablas tienen
que quedar pobladas con estas reglas:

| Columna | Tipo | Regla |
|---|---|---|
| `n_documento` | `INT` | DNI sin puntos; clave primaria |
| `nombre_apellido` | `NVARCHAR(120)` | `APELLIDO NOMBRE...`, como el padrón |
| `apellido` | `NVARCHAR(60)` | Opcional; apellido ya separado (se prefiere si está) |
| `nombre` | `NVARCHAR(60)` | Opcional; nombres ya separados |
| `legajo` | `INT` | Número de legajo (la app ignora `legajo = 0`) |
| `sexo` | `CHAR(1)` | `M` o `F` (o `NULL`) |
| `f_nacimiento` | `DATE` | `NOT NULL`; si se desconoce, `'1900-01-01'` |
| `telefono` | `VARCHAR(30)` | Solo dígitos; sin guiones ni espacios |
| `f_ingreso` | `DATE` | `NOT NULL`; la app calcula antigüedad = año actual − año de ingreso |
| `f_baja` | `DATE` | `NULL` = activo (la app filtra `f_baja IS NULL`) |
| `n_documeto` (banco) | `INT` | Mismo valor que `n_documento` |
| `cbu` | `CHAR(22)` | 22 dígitos; si falta, `'0000000000000000000000'` |
| `cuil` | `CHAR(11)` | 11 dígitos; si falta, `'000000000000'` |

La app hace `INNER JOIN` por documento: **una persona sin fila en
`si_personal_banco` no aparece** en el informe. Las fechas vacías se pueden
cargar como `'1900-01-01'` (la app las trata como edad 0).

### Cómo se cargó `APLICATIVO` (dic. 2026)

- Fuente: `CAS/CAS/Union todo 2612.xlsx` (hoja activa `Hoja2`, 1.007 filas).
- `n_documento`: se derivó del CUIL (dígitos 3 a 10). En el padrón hay **un
  legajo con el mismo CUIL que otro** (el legajo 2211 comparte CUIL con el 17,
  con CBU en ceros); como `n_documento` es clave primaria, a ese legajo se le
  asignó un documento técnico (`900002211`) para poder cargar ambos. Su CUIL y
  CBU de origen se conservaron.
- `apellido`/`nombre`: columnas separadas del padrón. `nombre_apellido`: la
  unión de ambas.
- `f_ingreso`: el padrón trae `ANTIGÜEDAD` en años; se cargó `año 2026 −
  antigüedad` con fecha `01/07` de ese año (la app calcula la antigüedad por
  diferencia de años; la fecha exacta de ingreso no viene en el Excel).
- `f_nacimiento`: del padrón; donde el Excel trae `00000000` se guarda
  `1900-01-01` y la app escribe `00000000` en el PEE (igual que el oficial).
- Los PEE de referencia del directorio (`PEE2612.txt`) calculan la **edad con
  año 2024** (edad = 2024 − año de nacimiento). La app calcula con el año
  actual (2026), así que el campo Edad puede verse +2 respecto de esos archivos;
  el resto de los campos de identidad se puede comparar contra el PEE oficial.

## 4. Configurar la app (Coolify)

En el recurso **Aplicativos** → *Environment Variables*:

| Variable | Valor |
|---|---|
| `DB_HOST` | `10.12.0.252` |
| `DB_PORT` | `1433` |
| `DB_NAME` | `APLICATIVO` |
| `DB_USER` | `aplicativos_ro` |
| `DB_PASSWORD` | la clave del login `aplicativos_ro` |
| `DB_ENCRYPT` | `yes` (SQL Server 2022 soporta TLS 1.2) |
| `DB_DRIVER` | `ODBC Driver 18 for SQL Server` (ya viene en la imagen) |
| `DB_TIMEOUT` | `6` (segundos; opcional) |

Después de guardar las variables, **redeploy/restart** de la app para que el
contenedor tome el entorno nuevo.

La consulta del módulo ya **no hardcodea** el nombre de la base: usa
`[dbo].[...]` sobre la base configurada en `DB_NAME`.

## 5. Verificar

1. **Prueba del login de la app** (desde la red del servidor):

   ```powershell
   sqlcmd -S 10.12.0.252 -U aplicativos_ro -P <clave> -d APLICATIVO -C -Q "SELECT COUNT(*) FROM dbo.si_personal_datos_generales WHERE f_baja IS NULL AND legajo <> 0"
   ```

2. **Desde la app**: ingresar a [Aplicativos](https://aplicativo.municipioderawson.gob.ar/),
   abrir **CAS** (menú superior) y subir una nómina. El POST de `/cas/` debería
   responder rápido y descargar el `PEE...txt`. Si la base está vacía, la app
   muestra *"No se pudo consultar la base de datos (sin registros)"*.
3. **Logs**: si falla, la app registra un warning con el intento y el error de
   ODBC (`log/`), y el mensaje en pantalla indica host/puerto. Un `Login timeout
   expired` es red/firewall; `Login failed for user 'aplicativos_ro'` es
   credenciales o autenticación mixta deshabilitada.

## Seguridad

- El login de la app es de **solo lectura** y con `SELECT` limitado a las dos
  tablas; no se usa `sa` para la app.
- Rotar la clave de `aplicativos_ro` cuando se pida (cambiarla en el servidor y
  en `DB_PASSWORD`, y redeploy).
- El tráfico de la app a SQL viaja cifrado (TLS) con `Encrypt=yes`; en red
  interna se acepta el certificado del servidor.
- **Limpiar CAS** guarda los archivos procesados en `tmp/limpiar_cas/` del
  contenedor (temporal, se borra en cada deploy); no los versiona ni los manda a
  servicios externos.

## Historial: el servidor anterior (`10.10.0.6`)

El SQL Server viejo (`10.10.0.6:1433`, base `liquidacion`, usuario `sa`) **no es
alcanzable desde el host de Coolify**: falta una ruta entre `10.12.0.0/16` y
`10.10.0.0/16` en el MikroTik (ver [`DEPLOY_COOLIFY.md`](DEPLOY_COOLIFY.md)).
Con el servidor nuevo (`10.12.0.252`, base `APLICATIVO`) alcanzable desde
Coolify, este script reemplaza ese camino sin tocar el servidor viejo. La base
`liquidacion` que creó la primera versión del script en `10.12.0.252` quedó
vacía; la app usa `APLICATIVO`.
