/* ============================================================================
   Aplicativos Municipalidad — base de datos de liquidación (SQL Server 2022)
   ----------------------------------------------------------------------------
   Crea:
     1) La base [APLICATIVO] (si no existe).
     2) Las tablas que consulta el módulo "CAS — Informe":
          dbo.si_personal_datos_generales
          dbo.si_personal_banco
     3) Índices y la relación (FK) entre ambas tablas.
     4) Un login de SOLO LECTURA para la aplicación: [aplicativos_ro].
     5) Consultas de verificación con los mismos campos que usa la app.

   Cómo ejecutarlo (con un login administrador del servidor):
     sqlcmd -S <IP_O_NOMBRE> -U <admin> -P <clave> -C -i crear_bd_aplicativo_mssql2022.sql
     (-C = confía en el certificado del servidor; normal en red interna)
     También se puede abrir y ejecutar desde SSMS.

   Antes de ejecutarlo:
     - Cambiá la clave del login [aplicativos_ro] en el bloque 5 ("LOGIN DE LA APP").
       Debe tener 12+ caracteres, mayúsculas, minúsculas, números y un símbolo.
       Esa misma clave va en la variable DB_PASSWORD de Coolify.
     - SQL Server debe aceptar autenticación mixta (SQL Server y Windows), tener
       TCP/IP habilitado en el puerto 1433 y permitir el acceso desde el host de
       Coolify (firewall de Windows / seguridad de red).
     - El login administrador debe poder crear bases y logins (sysadmin).

   IMPORTANTE — nombre con error de tipeo:
     dbo.si_personal_banco conserva la columna [n_documeto] (sin la segunda "n"),
     porque así la consulta el módulo CAS (apps/procesos/services/cas.py):
         banco.n_documeto = datos.n_documento
     NO renombrar esa columna. En dbo.si_personal_datos_generales sí es [n_documento].

   El script es idempotente: se puede volver a ejecutar sin duplicar objetos.
   No borra ni modifica datos existentes.
============================================================================ */

SET NOCOUNT ON;
GO

/* ── 1. Base de datos ─────────────────────────────────────────────────── */
IF DB_ID(N'APLICATIVO') IS NULL
BEGIN
    PRINT N'Creando base [APLICATIVO]...';
    EXEC (N'CREATE DATABASE [APLICATIVO];');
END
ELSE
    PRINT N'La base [APLICATIVO] ya existe: no se crea de nuevo.';
GO

USE [APLICATIVO];
GO

SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
GO

/* ── 2. Tabla: datos generales del personal ───────────────────────────── */
IF OBJECT_ID(N'dbo.si_personal_datos_generales', N'U') IS NULL
BEGIN
    PRINT N'Creando dbo.si_personal_datos_generales...';
    CREATE TABLE dbo.si_personal_datos_generales
    (
        n_documento     INT           NOT NULL,   -- DNI, sin puntos
        nombre_apellido NVARCHAR(120) NOT NULL,   -- "APELLIDO NOMBRE..." como en el padrón
        apellido        NVARCHAR(60)  NULL,       -- apellido tal cual el padrón (opcional)
        nombre          NVARCHAR(60)  NULL,       -- nombres tal cual el padrón (opcional)
        legajo          INT           NOT NULL,
        sexo            CHAR(1)       NULL,       -- 'M' / 'F'
        f_nacimiento    DATE          NOT NULL,   -- si no se conoce: '1900-01-01'
        telefono        VARCHAR(30)   NULL,       -- solo dígitos, sin guiones ni espacios
        f_ingreso       DATE          NOT NULL,   -- si no se conoce: '1900-01-01'
        f_baja          DATE          NULL,       -- NULL = activo (filtro de la app)

        CONSTRAINT PK_si_personal_datos_generales PRIMARY KEY CLUSTERED (n_documento),
        CONSTRAINT CK_datos_nombre_apellido CHECK (LEN(LTRIM(RTRIM(nombre_apellido))) > 0),
        CONSTRAINT CK_datos_legajo CHECK (legajo >= 0),
        CONSTRAINT CK_datos_sexo CHECK (sexo IS NULL OR sexo IN ('M', 'F')),
        CONSTRAINT CK_datos_fechas CHECK (f_baja IS NULL OR f_baja >= f_ingreso)
    );
END
GO

/* Columnas opcionales para nombres ya separados (compatibilidad con bases creadas
   con la versión anterior del script). Si están NULL, la app reparte
   nombre_apellido por la mitad como la aplicación original. */
IF COL_LENGTH(N'dbo.si_personal_datos_generales', N'apellido') IS NULL
    ALTER TABLE dbo.si_personal_datos_generales ADD apellido NVARCHAR(60) NULL;
IF COL_LENGTH(N'dbo.si_personal_datos_generales', N'nombre') IS NULL
    ALTER TABLE dbo.si_personal_datos_generales ADD nombre NVARCHAR(60) NULL;
GO

/* ── 3. Tabla: datos bancarios ────────────────────────────────────────── */
IF OBJECT_ID(N'dbo.si_personal_banco', N'U') IS NULL
BEGIN
    PRINT N'Creando dbo.si_personal_banco...';
    CREATE TABLE dbo.si_personal_banco
    (
        n_documeto INT      NOT NULL,             -- OJO: sin la segunda "n" (nombre histórico)
        cbu        CHAR(22) NOT NULL,             -- 22 dígitos
        cuil       CHAR(11) NOT NULL,             -- 11 dígitos (prefijo 20/23/24/27...)

        CONSTRAINT PK_si_personal_banco PRIMARY KEY CLUSTERED (n_documeto),
        CONSTRAINT FK_banco_datos FOREIGN KEY (n_documeto)
            REFERENCES dbo.si_personal_datos_generales (n_documento)
            ON DELETE CASCADE,
        CONSTRAINT CK_banco_cbu CHECK (cbu NOT LIKE '%[^0-9]%' AND LEN(cbu) = 22),
        CONSTRAINT CK_banco_cuil CHECK (cuil NOT LIKE '%[^0-9]%' AND LEN(cuil) = 11)
    );
END
GO

/* ── 4. Índices ───────────────────────────────────────────────────────── */
IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE name = N'IX_datos_legajo'
                 AND object_id = OBJECT_ID(N'dbo.si_personal_datos_generales'))
BEGIN
    CREATE NONCLUSTERED INDEX IX_datos_legajo
        ON dbo.si_personal_datos_generales (legajo)
        INCLUDE (f_baja, nombre_apellido);
END
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE name = N'IX_datos_nombre'
                 AND object_id = OBJECT_ID(N'dbo.si_personal_datos_generales'))
BEGIN
    CREATE NONCLUSTERED INDEX IX_datos_nombre
        ON dbo.si_personal_datos_generales (nombre_apellido);
END
GO

IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE name = N'IX_banco_cuil'
                 AND object_id = OBJECT_ID(N'dbo.si_personal_banco'))
BEGIN
    CREATE NONCLUSTERED INDEX IX_banco_cuil
        ON dbo.si_personal_banco (cuil);
END
GO

/* ── 5. LOGIN DE LA APP (solo lectura) ────────────────────────────────── */
/* ⚠ CAMBIAR LA CLAVE antes de ejecutar y usar la misma en DB_PASSWORD. */
USE [master];
GO

IF SUSER_ID(N'aplicativos_ro') IS NULL
BEGIN
    PRINT N'Creando login [aplicativos_ro]...';
    CREATE LOGIN [aplicativos_ro]
        WITH PASSWORD = N'Cambiar-Esta-Clave-2026!',
             DEFAULT_DATABASE = [APLICATIVO],
             CHECK_EXPIRATION = OFF,
             CHECK_POLICY = ON;
END
ELSE
    PRINT N'El login [aplicativos_ro] ya existe: no se toca su clave.';
GO

USE [APLICATIVO];
GO

IF DATABASE_PRINCIPAL_ID(N'aplicativos_ro') IS NULL
BEGIN
    CREATE USER [aplicativos_ro] FOR LOGIN [aplicativos_ro] WITH DEFAULT_SCHEMA = [dbo];
END
GO

-- Permiso mínimo: SELECT únicamente en las dos tablas que consulta la app.
GRANT SELECT ON OBJECT::dbo.si_personal_datos_generales TO [aplicativos_ro];
GRANT SELECT ON OBJECT::dbo.si_personal_banco TO [aplicativos_ro];
GO

/* ── 6. Datos de prueba (opcional) ────────────────────────────────────── */
/*
   Descomentar para probar el módulo con dos personas ficticias.
   Después borrarlas:
       DELETE FROM dbo.si_personal_banco;
       DELETE FROM dbo.si_personal_datos_generales;

INSERT INTO dbo.si_personal_datos_generales
    (n_documento, nombre_apellido, legajo, sexo, f_nacimiento, telefono, f_ingreso, f_baja)
VALUES
    (30111222, N'PEREZ JUAN CARLOS', 1001, 'M', '1980-05-14', '2644000000', '2010-03-01', NULL),
    (31222333, N'GOMEZ MARIA LAURA', 1002, 'F', '1985-09-22', '2644000001', '2015-06-15', NULL);

INSERT INTO dbo.si_personal_banco (n_documeto, cbu, cuil)
VALUES
    (30111222, '045000700280007134', '20301112221'),
    (31222333, '045000700280007135', '27312223334');
*/
GO

/* ── 7. Verificación ──────────────────────────────────────────────────── */
PRINT N'Objetos en [APLICATIVO]:';
SELECT t.name AS tabla,
       (SELECT COUNT(*) FROM sys.columns AS c WHERE c.object_id = t.object_id) AS columnas
FROM sys.tables AS t
WHERE t.name IN (N'si_personal_datos_generales', N'si_personal_banco')
ORDER BY t.name;
GO

-- Personas activas (mismo filtro que usa la aplicación)
SELECT COUNT(*) AS personas_activas
FROM dbo.si_personal_datos_generales
WHERE f_baja IS NULL AND legajo <> 0;
GO

-- Consulta equivalente a la del módulo CAS (primeras 20 filas)
SELECT TOP (20)
       d.nombre_apellido                      AS [NOMBRE y APELLIDO]
      ,d.apellido                             AS [Apellido]
      ,d.nombre                               AS [Nombre]
      ,b.cbu                                  AS [CBU]
      ,b.cuil                                 AS [CUIL]
      ,d.legajo                               AS [Legajo]
      ,LEFT(d.sexo, 1)                        AS [Sexo]
      ,FORMAT(d.f_nacimiento, 'yyyy-MM-dd')   AS [Fecha de nacimiento]
      ,d.telefono                             AS [Teléfono]
      ,FORMAT(d.f_ingreso, 'yyyy-MM-dd')      AS [FECHA DE INGRESO]
FROM dbo.si_personal_datos_generales AS d
INNER JOIN dbo.si_personal_banco AS b
        ON b.n_documeto = d.n_documento
WHERE d.f_baja IS NULL
  AND d.legajo <> 0
ORDER BY d.nombre_apellido ASC;
GO

PRINT N'Listo. Para la app: DB_HOST=<IP>, DB_PORT=1433, DB_NAME=APLICATIVO, '
    + N'DB_USER=aplicativos_ro, DB_PASSWORD=<clave>, DB_ENCRYPT=yes.';
GO
