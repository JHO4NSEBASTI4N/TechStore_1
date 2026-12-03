"""Configuración aislada de pruebas del backend TechStore.

Por defecto crea una base temporal por ejecución, carga el script SQL real,
aplica la migración, ejecuta las pruebas con FastAPI TestClient y elimina la
base al terminar. Nunca elimina ni modifica ``techstore_db``.

Variables opcionales:
    TECHSTORE_TEST_DB_NAME       Nombre de la base temporal.
    TECHSTORE_TEST_DB_HOST       Host para la API (127.0.0.1).
    TECHSTORE_TEST_DB_PORT       Puerto para la API (3306).
    TECHSTORE_TEST_DB_USER       Usuario de aplicación (DB_USER o techstore).
    TECHSTORE_TEST_DB_PASSWORD   Clave de aplicación (DB_PASSWORD).
    TECHSTORE_TEST_ADMIN_USER    Usuario administrador para preparar la BD.
    TECHSTORE_TEST_ADMIN_PASSWORD
    TECHSTORE_TEST_SOCKET        Socket MariaDB/MySQL para administración.
    TECHSTORE_TEST_KEEP_DB=1     Conserva la base temporal al finalizar.
    TECHSTORE_TEST_SKIP_DB=1     Ejecuta únicamente pruebas sin base de datos.
"""

from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
SQL_SCHEMA = BACKEND / "app" / "database" / "techstore_db.sql"
SQL_MIGRATION = BACKEND / "app" / "database" / "migracion_costos_historicos.sql"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SKIP_DB = os.getenv("TECHSTORE_TEST_SKIP_DB", "").strip().lower() in {"1", "true", "yes"}
TEST_DB_NAME = os.getenv("TECHSTORE_TEST_DB_NAME", f"techstore_pytest_{os.getpid()}")
DB_HOST = os.getenv("TECHSTORE_TEST_DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("TECHSTORE_TEST_DB_PORT", "3306")
DB_USER = os.getenv("TECHSTORE_TEST_DB_USER") or os.getenv("DB_USER") or "techstore"
DB_PASSWORD = os.getenv("TECHSTORE_TEST_DB_PASSWORD")
if DB_PASSWORD is None:
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_SOCKET = os.getenv("TECHSTORE_TEST_SOCKET", "/run/mysqld/mysqld.sock")
KEEP_DB = os.getenv("TECHSTORE_TEST_KEEP_DB", "").strip().lower() in {"1", "true", "yes"}

ADMIN_EMAIL = "admin@techstore.com"
VENDEDOR_EMAIL = "vendedor@techstore.com"
BODEGA_EMAIL = "bodega@techstore.com"
ADMIN_PASSWORD = "Admin123*"
VENDEDOR_PASSWORD = "Vendedor123*"
BODEGA_PASSWORD = "Bodega123*"


def _load_backend_env() -> dict[str, str]:
    """Lee backend/.env sin exponerlo; solo para credenciales de prueba local."""
    env_file = BACKEND / ".env"
    values: dict[str, str] = {}
    if not env_file.exists():
        return values
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


_backend_env = _load_backend_env()
DB_USER = DB_USER or _backend_env.get("DB_USER", "techstore")
if not DB_PASSWORD:
    DB_PASSWORD = _backend_env.get("DB_PASSWORD", "")

# Copiar solo el ZIP no incluye backend/.env (a propósito: tiene credenciales).
# Si no hay usuario ni clave configurados, las pruebas que necesitan base se
# omiten en vez de fallar con "Access denied".
CREDENCIALES_DB = bool(
    os.getenv("TECHSTORE_TEST_DB_USER")
    or os.getenv("TECHSTORE_TEST_DB_PASSWORD")
    or _backend_env.get("DB_USER")
    or _backend_env.get("DB_PASSWORD")
)


def _find_sql_client() -> str:
    for candidate in ("mariadb", "mysql"):
        path = shutil.which(candidate)
        if path:
            return path
    raise RuntimeError("No se encontró el cliente mariadb/mysql para preparar las pruebas.")


def _admin_command(database: str | None = None) -> list[str]:
    """Comando administrador; prioriza socket local y permite override por entorno."""
    client = _find_sql_client()
    admin_user = os.getenv("TECHSTORE_TEST_ADMIN_USER")
    admin_password = os.getenv("TECHSTORE_TEST_ADMIN_PASSWORD")
    if admin_user:
        cmd = [client, f"--user={admin_user}", f"--host={DB_HOST}", f"--port={DB_PORT}"]
        if admin_password:
            cmd.append(f"--password={admin_password}")
    elif Path(DB_SOCKET).exists():
        cmd = ["sudo", "-n", client, f"--socket={DB_SOCKET}", "--user=root"]
    else:
        cmd = [client, f"--user={DB_USER}", f"--host={DB_HOST}", f"--port={DB_PORT}"]
        if DB_PASSWORD:
            cmd.append(f"--password={DB_PASSWORD}")
    if database:
        cmd.append(database)
    return cmd


def _run_sql(sql: str, *, database: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _admin_command(database),
        input=sql,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )


def _run_sql_or_raise(sql: str, *, database: str | None = None, timeout: int = 120) -> str:
    result = _run_sql(sql, database=database, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(
            "Falló la preparación SQL de pruebas.\n"
            f"STDOUT:\n{result.stdout[-4000:]}\nSTDERR:\n{result.stderr[-4000:]}"
        )
    return result.stdout


def _build_schema_sql() -> str:
    source = SQL_SCHEMA.read_text(encoding="utf-8")
    source = source.replace("DROP DATABASE IF EXISTS techstore_db;", f"DROP DATABASE IF EXISTS {TEST_DB_NAME};")
    source = source.replace("CREATE DATABASE techstore_db", f"CREATE DATABASE {TEST_DB_NAME}")
    source = source.replace("USE techstore_db;", f"USE {TEST_DB_NAME};")
    return source


def _build_migration_sql() -> str:
    return SQL_MIGRATION.read_text(encoding="utf-8").replace(
        "USE techstore_db;", f"USE {TEST_DB_NAME};"
    )


def _admin_value(sql: str) -> str:
    result = _run_sql_or_raise(sql)
    return result.strip().splitlines()[-1].strip() if result.strip() else ""


def _db_is_available() -> tuple[bool, str]:
    try:
        _run_sql_or_raise("SELECT 1;", timeout=15)
        return True, ""
    except Exception as exc:  # pragma: no cover - depende del entorno local
        return False, str(exc)


def _app_can_connect() -> tuple[bool, str]:
    """Comprueba que la cuenta de la aplicación (DB_USER/DB_PASSWORD) conecta.

    El cliente de línea de comandos puede entrar como administrador por socket
    y crear la base, pero la API se conecta como ``DB_USER``. Si esa cuenta no
    existe o la clave no coincide, la suite fallaría en cientos de pruebas con
    "Access denied"; se detecta antes para explicarlo una sola vez.
    """
    try:
        client = _find_sql_client()
    except RuntimeError as exc:
        return False, str(exc)
    cmd = [client, f"--user={DB_USER}", f"--host={DB_HOST}", f"--port={DB_PORT}"]
    if DB_PASSWORD:
        cmd.append(f"--password={DB_PASSWORD}")
    cmd += ["--connect-timeout=5", "-e", "SELECT 1;"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
    except Exception as exc:  # pragma: no cover - depende del entorno local
        return False, str(exc)
    if result.returncode != 0:
        return False, (result.stderr or result.stdout).strip()[-600:]
    return True, ""


def pytest_collection_modifyitems(config, items):  # noqa: ARG001
    """Omite las pruebas de integración cuando no hay base configurada.

    Permite que ``pytest`` termine limpio tras descomprimir el ZIP, sin
    ``backend/.env`` y sin MySQL: se ejecutan las pruebas unitarias y el
    resto queda marcado como omitido con el motivo a la vista.
    """
    if SKIP_DB or CREDENCIALES_DB:
        return
    motivo = pytest.mark.skip(
        reason=(
            "Sin credenciales de base de datos: copia backend/.env.example a "
            "backend/.env o define TECHSTORE_TEST_DB_USER/PASSWORD; también "
            "puedes usar TECHSTORE_TEST_SKIP_DB=1"
        )
    )
    for item in items:
        if "test_database" in item.fixturenames or "app_context" in item.fixturenames:
            item.add_marker(motivo)


@dataclass
class APITokens:
    admin: str
    vendedor: str
    bodeguero: str

    def header(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    @property
    def admin_h(self) -> dict[str, str]:
        return self.header(self.admin)

    @property
    def vendedor_h(self) -> dict[str, str]:
        return self.header(self.vendedor)

    @property
    def bodeguero_h(self) -> dict[str, str]:
        return self.header(self.bodeguero)


class TechStoreContext:
    """Cliente API y utilidades de alto nivel para escribir pruebas legibles."""

    def __init__(self, client: Any, tokens: APITokens, session_factory: Callable[[], Any], models: dict[str, Any]):
        self.client = client
        self.tokens = tokens
        self.Session = session_factory
        self.m = models

    # --- HTTP -------------------------------------------------------------
    def request(self, method: str, path: str, *, token: str | None = None, **kwargs: Any):
        headers = dict(kwargs.pop("headers", {}) or {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self.client.request(method, path, headers=headers, **kwargs)

    def get(self, path: str, *, token: str | None = None, **kwargs: Any):
        return self.request("GET", path, token=token, **kwargs)

    def post(self, path: str, *, token: str | None = None, **kwargs: Any):
        return self.request("POST", path, token=token, **kwargs)

    def put(self, path: str, *, token: str | None = None, **kwargs: Any):
        return self.request("PUT", path, token=token, **kwargs)

    def patch(self, path: str, *, token: str | None = None, **kwargs: Any):
        return self.request("PATCH", path, token=token, **kwargs)

    def delete(self, path: str, *, token: str | None = None, **kwargs: Any):
        return self.request("DELETE", path, token=token, **kwargs)

    # --- Datos de prueba --------------------------------------------------
    def crear_producto(
        self,
        *,
        sku: str = "TEST-001",
        nombre: str = "Producto de prueba",
        marca: str = "TestBrand",
        precio_compra: float = 1000,
        precio_venta: float = 1500,
        stock_actual: int = 10,
        stock_minimo: int = 2,
        id_categoria: int = 1,
        id_proveedor: int = 1,
        estado: str = "activo",
        token: str | None = None,
        expected: int = 201,
    ) -> dict[str, Any]:
        response = self.post(
            "/api/v1/productos/",
            token=token or self.tokens.admin,
            json={
                "id_categoria": id_categoria,
                "id_proveedor": id_proveedor,
                "sku": sku,
                "nombre": nombre,
                "marca": marca,
                "precio_compra": precio_compra,
                "precio_venta": precio_venta,
                "stock_minimo": stock_minimo,
                "estado": estado,
            },
        )
        assert response.status_code == expected, response.text
        creado = response.json()
        # Regla del instructor: el alta nace con stock 0 y el inventario solo
        # cambia por movimientos. Si la prueba necesita existencias, se
        # registra un ajuste positivo como haría el bodeguero.
        if expected == 201 and stock_actual:
            ajuste = self.post(
                "/api/v1/inventario/ajustes",
                token=self.tokens.admin,
                json={
                    "id_producto": creado["id_producto"],
                    "tipo_movimiento": "ajuste_positivo",
                    "cantidad": int(stock_actual),
                    "motivo": "Stock inicial preparado para la prueba",
                },
            )
            assert ajuste.status_code == 201, ajuste.text
            creado["stock_actual"] = int(stock_actual)
        return creado

    def crear_compra(
        self,
        *,
        id_producto: int,
        cantidad: int = 5,
        precio_unitario: float = 1000,
        id_proveedor: int = 1,
        numero_factura: str = "FC-TEST-001",
        estado: str = "recibida",
        impuesto_porcentaje: float = 0,
        token: str | None = None,
        expected: int = 201,
    ) -> dict[str, Any]:
        response = self.post(
            "/api/v1/compras/",
            token=token or self.tokens.admin,
            json={
                "id_proveedor": id_proveedor,
                "numero_factura": numero_factura,
                "impuesto_porcentaje": impuesto_porcentaje,
                "estado": estado,
                "detalles": [
                    {
                        "id_producto": id_producto,
                        "cantidad": cantidad,
                        "precio_unitario": precio_unitario,
                    }
                ],
            },
        )
        assert response.status_code == expected, response.text
        return response.json()

    def crear_venta(
        self,
        *,
        id_producto: int,
        cantidad: int = 2,
        id_cliente: int = 1,
        precio_unitario: float | None = None,
        descuento: float = 0,
        impuesto_porcentaje: float = 0,
        numero_factura: str | None = "FV-TEST-001",
        metodo_pago: str = "efectivo",
        token: str | None = None,
        expected: int = 201,
    ) -> dict[str, Any]:
        detalle: dict[str, Any] = {
            "id_producto": id_producto,
            "cantidad": cantidad,
            "descuento": descuento,
        }
        if precio_unitario is not None:
            detalle["precio_unitario"] = precio_unitario
        body: dict[str, Any] = {
            "id_cliente": id_cliente,
            "metodo_pago": metodo_pago,
            "impuesto_porcentaje": impuesto_porcentaje,
            "detalles": [detalle],
        }
        if numero_factura is not None:
            body["numero_factura"] = numero_factura
        response = self.post(
            "/api/v1/ventas/",
            token=token or self.tokens.vendedor,
            json=body,
        )
        assert response.status_code == expected, response.text
        return response.json()

    def ajuste(
        self,
        *,
        id_producto: int,
        tipo_movimiento: str = "ajuste_positivo",
        cantidad: int = 1,
        motivo: str = "Ajuste de prueba automatizada",
        token: str | None = None,
        expected: int = 201,
    ) -> dict[str, Any]:
        response = self.post(
            "/api/v1/inventario/ajustes",
            token=token or self.tokens.admin,
            json={
                "id_producto": id_producto,
                "tipo_movimiento": tipo_movimiento,
                "cantidad": cantidad,
                "motivo": motivo,
            },
        )
        assert response.status_code == expected, response.text
        return response.json()

    # --- Consultas directas ----------------------------------------------
    def scalar(self, callback: Callable[[Any], Any]) -> Any:
        with self.Session() as db:
            return callback(db)

    def stock(self, id_producto: int) -> int:
        def query(db: Any) -> int:
            producto = db.query(self.m["Producto"]).filter_by(id_producto=id_producto).one()
            return int(producto.stock_actual)

        return int(self.scalar(query))

    def producto_db(self, id_producto: int) -> Any:
        def query(db: Any) -> Any:
            return db.query(self.m["Producto"]).filter_by(id_producto=id_producto).one()

        return self.scalar(query)

    def detalle_compra_db(self, id_compra: int) -> Any:
        def query(db: Any) -> Any:
            return (
                db.query(self.m["DetalleCompra"])
                .filter_by(id_compra=id_compra)
                .order_by(self.m["DetalleCompra"].id_detalle_compra)
                .all()
            )

        return self.scalar(query)

    def detalle_venta_db(self, id_venta: int) -> Any:
        def query(db: Any) -> Any:
            return (
                db.query(self.m["DetalleVenta"])
                .filter_by(id_venta=id_venta)
                .order_by(self.m["DetalleVenta"].id_detalle_venta)
                .all()
            )

        return self.scalar(query)

    def movimientos_db(self, id_producto: int | None = None) -> list[Any]:
        def query(db: Any) -> list[Any]:
            q = db.query(self.m["MovimientoInventario"])
            if id_producto is not None:
                q = q.filter_by(id_producto=id_producto)
            return q.order_by(self.m["MovimientoInventario"].id_movimiento).all()

        return self.scalar(query)

    def auditoria_db(self, **filters: Any) -> list[Any]:
        def query(db: Any) -> list[Any]:
            q = db.query(self.m["Auditoria"])
            for key, value in filters.items():
                q = q.filter(getattr(self.m["Auditoria"], key) == value)
            return q.order_by(self.m["Auditoria"].id_auditoria).all()

        return self.scalar(query)

    def ultimo_evento(self, **filters: Any) -> Any | None:
        eventos = self.auditoria_db(**filters)
        return eventos[-1] if eventos else None


def _truncate_and_seed(session_factory: Callable[[], Any], models: dict[str, Any], hash_password: Callable[[str], str]) -> None:
    """Reinicia datos transaccionales y deja maestros deterministas."""
    with session_factory() as db:
        db.execute(__import__("sqlalchemy").text("SET FOREIGN_KEY_CHECKS=0"))
        for table in (
            "auditoria",
            "movimientos_inventario",
            "detalle_ventas",
            "ventas",
            "detalle_compras",
            "compras",
            "productos",
            "clientes",
            "proveedores",
            "categorias",
            "usuarios",
        ):
            db.execute(__import__("sqlalchemy").text(f"TRUNCATE TABLE {table}"))
        db.execute(__import__("sqlalchemy").text("SET FOREIGN_KEY_CHECKS=1"))

        db.add_all(
            [
                models["Usuario"](id_usuario=1, nombre="Admin", apellido="TechStore", email=ADMIN_EMAIL, password_hash=hash_password(ADMIN_PASSWORD), rol="administrador", estado="activo"),
                models["Usuario"](id_usuario=2, nombre="Vendedor", apellido="TechStore", email=VENDEDOR_EMAIL, password_hash=hash_password(VENDEDOR_PASSWORD), rol="vendedor", estado="activo"),
                models["Usuario"](id_usuario=3, nombre="Bodega", apellido="TechStore", email=BODEGA_EMAIL, password_hash=hash_password(BODEGA_PASSWORD), rol="bodeguero", estado="activo"),
                models["Categoria"](id_categoria=1, nombre="Perifericos", descripcion="Pruebas", estado="activa"),
                models["Categoria"](id_categoria=2, nombre="Portatiles", descripcion="Pruebas", estado="activa"),
                models["Categoria"](id_categoria=3, nombre="Inactiva", descripcion="Pruebas", estado="inactiva"),
                models["Proveedor"](id_proveedor=1, nit="900000001-1", razon_social="Proveedor Uno", email="proveedor1@test.com", ciudad="Bogota", estado="activo"),
                models["Proveedor"](id_proveedor=2, nit="900000002-2", razon_social="Proveedor Dos", email="proveedor2@test.com", ciudad="Medellin", estado="activo"),
                models["Proveedor"](id_proveedor=3, nit="900000003-3", razon_social="Proveedor Inactivo", email="proveedor3@test.com", ciudad="Cali", estado="inactivo"),
                models["Cliente"](id_cliente=1, tipo_documento="CC", numero_documento="10000001", nombre="Cliente", apellido="Activo", email="cliente1@test.com", estado="activo"),
                models["Cliente"](id_cliente=2, tipo_documento="NIT", numero_documento="900000004-4", nombre="Cliente", apellido="Inactivo", email="cliente2@test.com", estado="inactivo"),
            ]
        )
        db.commit()


@pytest.fixture(scope="session")
def test_database() -> dict[str, Any]:
    """Crea una base temporal con el script real + migración y la elimina al final."""
    if SKIP_DB:
        pytest.skip("TECHSTORE_TEST_SKIP_DB=1: prueba de integración omitida")
    available, error = _db_is_available()
    if not available:
        pytest.skip(
            "Pruebas de integración omitidas: no se pudo usar MySQL/MariaDB.\n"
            "  - Comprueba que el servidor esté iniciado.\n"
            "  - Añade al PATH los comandos 'mariadb' o 'mysql' "
            "(en XAMPP: C:\\xampp\\mysql\\bin).\n"
            "  - Para ejecutar solo las pruebas unitarias: TECHSTORE_TEST_SKIP_DB=1\n"
            f"  Detalle: {error[-600:]}"
        )
    conecta, detalle_conexion = _app_can_connect()
    if not conecta:
        pytest.skip(
            "Pruebas de integración omitidas: la cuenta de la aplicación no "
            f"puede conectarse a MySQL/MariaDB (usuario '{DB_USER}').\n"
            "  - Revisa DB_USER y DB_PASSWORD en backend/.env "
            f"(archivo {'encontrado' if (BACKEND / '.env').exists() else 'NO encontrado; copia backend/.env.example'}).\n"
            "  - Crea la cuenta en MySQL si aún no existe.\n"
            "  - Para ejecutar solo las pruebas unitarias: TECHSTORE_TEST_SKIP_DB=1\n"
            f"  Detalle: {detalle_conexion}"
        )

    _run_sql_or_raise(f"DROP DATABASE IF EXISTS {TEST_DB_NAME};")
    _run_sql_or_raise(_build_schema_sql(), timeout=180)
    _run_sql_or_raise(_build_migration_sql(), timeout=180)
    # El usuario de aplicación solo necesita permisos sobre la base temporal.
    # Se conceden únicamente si la cuenta existe y el administrador puede hacerlo.
    safe_user = DB_USER.replace("'", "''")
    for host in sorted({DB_HOST, "127.0.0.1", "localhost"}):
        safe_host = host.replace("'", "''")
        _run_sql(
            f"GRANT ALL PRIVILEGES ON `{TEST_DB_NAME}`.* TO '{safe_user}'@'{safe_host}';",
            timeout=30,
        )

    os.environ["DB_HOST"] = DB_HOST
    os.environ["DB_PORT"] = DB_PORT
    os.environ["DB_USER"] = DB_USER
    os.environ["DB_PASSWORD"] = DB_PASSWORD
    os.environ["DB_NAME"] = TEST_DB_NAME
    os.environ["APP_ENV"] = "development"

    yield {"name": TEST_DB_NAME, "sql": _run_sql_or_raise}

    if KEEP_DB:
        print(f"\nBase temporal conservada: {TEST_DB_NAME}")
    else:
        _run_sql(f"DROP DATABASE IF EXISTS {TEST_DB_NAME};", timeout=60)
        safe_user = DB_USER.replace("'", "''")
        for host in sorted({DB_HOST, "127.0.0.1", "localhost"}):
            safe_host = host.replace("'", "''")
            _run_sql(
                f"REVOKE ALL PRIVILEGES ON `{TEST_DB_NAME}`.* FROM '{safe_user}'@'{safe_host}';",
                timeout=30,
            )


@pytest.fixture(scope="session")
def app_context(test_database: dict[str, Any]) -> dict[str, Any]:
    """Importa la app después de apuntar DB_NAME a la base temporal."""
    from tests._cliente_httpx import TestClient

    import backend.app.models  # noqa: F401
    from backend.app.core.security import hash_password
    import backend.app.database.conexion as conexion

    # Si un módulo importó la conexión antes del fixture, se reconstruye el
    # engine para que la API jamás use la base real durante pytest.
    if conexion.DB_NAME != TEST_DB_NAME:
        conexion.engine.dispose()
        conexion.DB_HOST = DB_HOST
        conexion.DB_PORT = DB_PORT
        conexion.DB_USER = DB_USER
        conexion.DB_PASSWORD = DB_PASSWORD
        conexion.DB_NAME = TEST_DB_NAME
        from urllib.parse import quote_plus
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        url = (
            f"mysql+pymysql://{DB_USER}:{quote_plus(DB_PASSWORD)}"
            f"@{DB_HOST}:{DB_PORT}/{TEST_DB_NAME}?charset=utf8mb4"
        )
        conexion.engine = create_engine(url, pool_pre_ping=True, future=True)
        conexion.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=conexion.engine
        )
        conexion.get_db.__globals__["SessionLocal"] = conexion.SessionLocal

    SessionLocal = conexion.SessionLocal
    engine = conexion.engine
    from backend.app.main import app
    from backend.app.models.auditoria import Auditoria
    from backend.app.models.categoria import Categoria
    from backend.app.models.cliente import Cliente
    from backend.app.models.compra import Compra, DetalleCompra
    from backend.app.models.movimiento_inventario import MovimientoInventario
    from backend.app.models.producto import Producto
    from backend.app.models.proveedor import Proveedor
    from backend.app.models.usuario import Usuario
    from backend.app.models.venta import DetalleVenta, Venta

    models = {
        "Auditoria": Auditoria,
        "Categoria": Categoria,
        "Cliente": Cliente,
        "Compra": Compra,
        "DetalleCompra": DetalleCompra,
        "MovimientoInventario": MovimientoInventario,
        "Producto": Producto,
        "Proveedor": Proveedor,
        "Usuario": Usuario,
        "Venta": Venta,
        "DetalleVenta": DetalleVenta,
    }
    return {
        "app": app,
        "TestClient": TestClient,
        "Session": SessionLocal,
        "engine": engine,
        "models": models,
        # Las fixtures reutilizan hashes deterministas solo para sembrar datos;
        # test_unit_seguridad_esquemas verifica la función bcrypt real.
        "hash_password": functools.lru_cache(maxsize=16)(hash_password),
        "sql": test_database["sql"],
    }


@pytest.fixture()
def reset_state(app_context: dict[str, Any]) -> None:
    """Cada prueba inicia con los mismos tres usuarios y maestros."""
    _truncate_and_seed(app_context["Session"], app_context["models"], app_context["hash_password"])


@pytest.fixture()
def api(app_context: dict[str, Any], reset_state: None) -> Any:
    TestClient = app_context["TestClient"]
    with TestClient(app_context["app"], raise_server_exceptions=False) as client:
        yield client


@pytest.fixture()
def tokens(api: Any, app_context: dict[str, Any]) -> APITokens:
    """Tokens JWT de negocio; la autenticación real se prueba en su módulo."""
    from backend.app.core.security import create_access_token

    with app_context["Session"]() as db:
        usuarios = {
            u.email: u
            for u in db.query(app_context["models"]["Usuario"])
            .filter(app_context["models"]["Usuario"].email.in_([
                ADMIN_EMAIL, VENDEDOR_EMAIL, BODEGA_EMAIL
            ]))
            .all()
        }
        return APITokens(
            admin=create_access_token(usuarios[ADMIN_EMAIL]),
            vendedor=create_access_token(usuarios[VENDEDOR_EMAIL]),
            bodeguero=create_access_token(usuarios[BODEGA_EMAIL]),
        )


@pytest.fixture()
def ctx(api: Any, app_context: dict[str, Any], tokens: APITokens) -> TechStoreContext:
    return TechStoreContext(api, tokens, app_context["Session"], app_context["models"])


@pytest.fixture()
def admin_headers(tokens: APITokens) -> dict[str, str]:
    return tokens.admin_h


@pytest.fixture()
def vendedor_headers(tokens: APITokens) -> dict[str, str]:
    return tokens.vendedor_h


@pytest.fixture()
def bodeguero_headers(tokens: APITokens) -> dict[str, str]:
    return tokens.bodeguero_h


@pytest.fixture()
def producto_factory(ctx: TechStoreContext) -> Callable[..., dict[str, Any]]:
    def factory(**overrides: Any) -> dict[str, Any]:
        return ctx.crear_producto(**overrides)

    return factory


@pytest.fixture()
def producto(ctx: TechStoreContext) -> dict[str, Any]:
    return ctx.crear_producto()


@pytest.fixture()
def compra(ctx: TechStoreContext, producto: dict[str, Any]) -> dict[str, Any]:
    return ctx.crear_compra(id_producto=producto["id_producto"])


@pytest.fixture()
def venta(ctx: TechStoreContext, producto: dict[str, Any]) -> dict[str, Any]:
    return ctx.crear_venta(id_producto=producto["id_producto"])


@pytest.fixture()
def sql_runner(test_database: dict[str, Any]) -> Callable[..., str]:
    return test_database["sql"]
