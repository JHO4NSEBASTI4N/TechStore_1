# Pruebas automatizadas del backend TechStore

La carpeta contiene tres tipos de pruebas complementarias:

1. **Suite `pytest` (nueva):** pruebas unitarias, integración con API y base de
   datos, restricciones SQL, migración y reto integrador.
2. **`test_regresiones.py`:** script histórico que requiere una API activa.
3. **`reto_integrador.py`:** script histórico del reto contra una base limpia.

## Requisitos

- Python 3.11 o superior.
- MySQL 8.0 o MariaDB 10.4+ en ejecución.
- Dependencias instaladas:

```bash
python -m pip install -r tests/requirements.txt
```

> **Importante:** instala siempre `tests/requirements.txt`, no solo `pytest`.
> Ese archivo incluye el cliente HTTP del `TestClient` (`httpx` y `httpx2`).
> Sin él, `pytest` falla al recolectar con
> `ModuleNotFoundError: No module named 'httpx'` o con
> `RuntimeError: The starlette.testclient module requires the httpx2 package`.

- Un usuario administrador local para crear/eliminar bases temporales.
  Por defecto se usa `sudo mariadb --socket=/run/mysqld/mysqld.sock`.
- Las credenciales de aplicación se leen de `DB_*` o de `backend/.env`.
  Nunca se imprimen.

## Ejecutar todo

```bash
python -m pip install -r tests/requirements.txt
pytest
```

Compatible con Starlette antiguas (usan `httpx`) y nuevas (prefieren
`httpx2`): `tests/_cliente_httpx.py` centraliza el import para que la suite
funcione en ambos casos.

La fixture `test_database` de `conftest.py`:

1. Crea una base única `techstore_pytest_<pid>`.
2. Carga `backend/app/database/techstore_db.sql`.
3. Ejecuta `migracion_costos_historicos.sql`.
4. Otorga acceso únicamente a esa base al usuario de aplicación.
5. Reinicia los datos antes de cada prueba.
6. Elimina la base al terminar.

**No modifica ni elimina `techstore_db`, `techstore_reto` ni `techstore_migracion`.**

## Ejecutar por categorías

```bash
# Pruebas unitarias, no necesitan base de datos
TECHSTORE_TEST_SKIP_DB=1 pytest tests/test_unit_seguridad_esquemas.py

# API, autenticación, roles y CRUD
pytest tests/test_api_sistema_auth.py tests/test_api_catalogos.py

# Compras, ventas, inventario y auditoría
pytest tests/test_api_compras.py tests/test_api_ventas.py tests/test_api_inventario_auditoria.py

# Reportes y exportaciones
pytest tests/test_api_reportes.py

# Restricciones SQL, migración y reto integrador
pytest tests/test_db_infra_migracion_reto.py
```

## Opciones del entorno de pruebas

| Variable | Uso |
|---|---|
| `TECHSTORE_TEST_DB_NAME` | Nombre de la base temporal |
| `TECHSTORE_TEST_DB_HOST` | Host para la API (por defecto `127.0.0.1`) |
| `TECHSTORE_TEST_DB_PORT` | Puerto (por defecto `3306`) |
| `TECHSTORE_TEST_DB_USER` | Usuario de aplicación |
| `TECHSTORE_TEST_DB_PASSWORD` | Clave del usuario de aplicación |
| `TECHSTORE_TEST_ADMIN_USER` | Usuario administrador de MySQL/MariaDB |
| `TECHSTORE_TEST_ADMIN_PASSWORD` | Clave del administrador |
| `TECHSTORE_TEST_SOCKET` | Socket local para administración |
| `TECHSTORE_TEST_KEEP_DB=1` | Conserva la base temporal al terminar |
| `TECHSTORE_TEST_SKIP_DB=1` | Omite pruebas que requieren base |

En un equipo donde el administrador no usa `sudo`/socket, configura
`TECHSTORE_TEST_ADMIN_USER` y `TECHSTORE_TEST_ADMIN_PASSWORD`.

## Cobertura

```bash
pytest --cov=app --cov-report=term-missing \
  --cov-report=html:docs/evidencias/cobertura_backend \
  --cov-report=xml:docs/evidencias/cobertura_backend.xml
```

`.coveragerc` omite los scripts operativos (`probar_api.py`,
`probar_conexion.py`, `inicializar_claves.py`) porque se ejecutan a mano y no
forman parte de la suite. Ese cálculo da 94 % sobre 2 777 sentencias; el
porcentaje sin excluirlos es 88 %.

El reporte HTML queda en `docs/evidencias/cobertura_backend/index.html` y el
resumen de texto en `docs/evidencias/cobertura_backend_resumen.txt`.

## Qué cubre la suite

- JWT, bcrypt, tokens alterados/expirados, usuarios inactivos, roles e IP.
- Login JSON, OAuth2, perfil, logout y auditoría.
- CRUD, filtros, búsquedas, duplicados, bajas lógicas y permisos de usuarios,
  categorías, proveedores, clientes y productos.
- Compras recibidas/pendientes, recepción, anulación, impuestos, redondeo,
  costo pactado, stock, kardex y rollback.
- Ventas, descuentos, impuestos, stock insuficiente, factura automática,
  costo histórico, anulación y reintegro.
- Ajustes de inventario, kardex, alertas y restricciones.
- Dashboard, reportes de compras/ventas, ranking y finanzas.
- Exportaciones reales Excel/PDF con validación de contenido y permisos.
- FK, CHECK, UNIQUE, columnas generadas y triggers de MariaDB/MySQL.
- Migración sobre esquema antiguo con compra a precio distinto del costo
  actual, doble ejecución y verificación de proveedores.
- Reto integrador: compra $27.700.000, ventas $7.045.000, costo $5.525.000,
  utilidad $1.520.000 y existencias 8/17/14/6.
- Reglas del instructor: el alta no acepta stock, el precio de venta se
  calcula por porcentaje, las validaciones de SKU/nombre responden en tiempo
  real y un producto repetido se rechaza aunque tenga otro código.


### Si la base de datos no está lista

`pytest` nunca se rompe por la base: si no encuentra MySQL/MariaDB, el cliente
`mysql`/`mariadb` o una cuenta válida, ejecuta las pruebas unitarias y marca las
de integración como **omitidas**, indicando el motivo exacto. Para que corran las
451 pruebas necesitas:

1. MySQL o MariaDB iniciado (XAMPP: `C:\xampp\mysql\bin\mysqld.exe`).
2. Los comandos `mariadb` o `mysql` en el `PATH`
   (XAMPP: añade `C:\xampp\mysql\bin`).
3. `backend/.env` con `DB_USER` y `DB_PASSWORD` de una cuenta que exista en tu
   MySQL. El ejemplo trae `DB_PASSWORD=` vacía: si tu cuenta tiene clave,
   escríbela.

```sql
-- crea la cuenta si aún no existe (ajusta la clave)
CREATE USER 'techstore'@'localhost' IDENTIFIED BY 'tu_clave';
GRANT ALL PRIVILEGES ON *.* TO 'techstore'@'localhost' WITH GRANT OPTION;
FLUSH PRIVILEGES;
```

Verifica antes de correr la suite:

```bash
mariadb --user=techstore --password=tu_clave -h 127.0.0.1 -e "SELECT 1;"
```

## Scripts históricos

Requieren API activa y una base preparada; no son recogidos por pytest:

```bash
python backend/app/probar_api.py
python tests/test_regresiones.py
python tests/reto_integrador.py
```

`test_regresiones.py` y `reto_integrador.py` deben ejecutarse contra una base
que coincida con `DB_NAME`; el reto requiere base limpia por sus facturas fijas.

Procedimiento aislado ya validado (no toca `techstore_db`; usa el usuario de
aplicación sobre `127.0.0.1`, que es el host con privilegios en este equipo):

```bash
DB=techstore_pytest_legacy
sudo mariadb --socket=/run/mysqld/mysqld.sock -e "DROP DATABASE IF EXISTS $DB; \
  CREATE DATABASE $DB CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; \
  GRANT ALL PRIVILEGES ON \`$DB\`.* TO 'techstore'@'127.0.0.1'; FLUSH PRIVILEGES;"
sed "s/techstore_db/$DB/g" backend/app/database/techstore_db.sql \
  | sudo mariadb --socket=/run/mysqld/mysqld.sock $DB
DB_NAME=$DB DB_HOST=127.0.0.1 DB_USER=techstore \
  python backend/app/inicializar_claves.py
DB_NAME=$DB DB_HOST=127.0.0.1 DB_USER=techstore \
  uvicorn app.main:app --app-dir backend --port 8011 &
TECHSTORE_API_URL=http://127.0.0.1:8011/api/v1 python tests/test_regresiones.py
TECHSTORE_API_URL=http://127.0.0.1:8011/api/v1 python tests/reto_integrador.py
```

No uses `'techstore'@'localhost'`: ese principal no existe aunque el socket
funcione; el GRANT falla con ERROR 1133 antes de cargar el esquema.
