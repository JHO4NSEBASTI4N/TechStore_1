"""Pruebas de base de datos, migración y reto integrador completo.

Estas pruebas verifican restricciones que no siempre se alcanzan por la API,
porque Pydantic y los servicios las validan antes. Se ejecutan contra la base
temporal preparada por ``conftest.py`` y contra una base antigua mínima para
probar la migración de forma literal.
"""

from __future__ import annotations

import os
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError, OperationalError, ProgrammingError

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "backend" / "app" / "database" / "migracion_costos_historicos.sql"


def _sql_error(db, statement: str, params: dict | None = None) -> Exception:
    with pytest.raises((DataError, IntegrityError, OperationalError, ProgrammingError)) as exc:
        db.execute(text(statement), params or {})
        db.commit()
    db.rollback()
    return exc.value


class TestEstructuraBase:
    def test_tablas_esperadas(self, app_context):
        with app_context["Session"]() as db:
            rows = db.execute(
                text(
                    "SELECT TABLE_NAME FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE()"
                )
            ).scalars().all()
        assert {
            "usuarios",
            "categorias",
            "proveedores",
            "clientes",
            "productos",
            "compras",
            "detalle_compras",
            "ventas",
            "detalle_ventas",
            "movimientos_inventario",
            "auditoria",
        } <= set(rows)

    @pytest.mark.parametrize(
        "tabla,columna,tipo",
        [
            ("productos", "id_proveedor", "int"),
            ("detalle_compras", "costo_unitario", "decimal"),
            ("detalle_ventas", "costo_unitario", "decimal"),
        ],
    )
    def test_columnas_obligatorias(self, app_context, tabla, columna, tipo):
        with app_context["Session"]() as db:
            row = db.execute(
                text(
                    "SELECT IS_NULLABLE, DATA_TYPE FROM information_schema.COLUMNS "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:tabla "
                    "AND COLUMN_NAME=:columna"
                ),
                {"tabla": tabla, "columna": columna},
            ).one()
        assert row.IS_NULLABLE == "NO"
        assert row.DATA_TYPE == tipo

    def test_indices_y_fks_proveedor(self, app_context):
        with app_context["Session"]() as db:
            index = db.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.STATISTICS "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='productos' "
                    "AND INDEX_NAME='idx_productos_proveedor'"
                )
            ).scalar()
            fk = db.execute(
                text(
                    "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
                    "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='productos' "
                    "AND CONSTRAINT_NAME='fk_productos_proveedor' "
                    "AND CONSTRAINT_TYPE='FOREIGN KEY'"
                )
            ).scalar()
        assert index == 1
        assert fk == 1

    def test_triggers_movimientos(self, app_context):
        with app_context["Session"]() as db:
            triggers = set(
                db.execute(
                    text(
                        "SELECT TRIGGER_NAME FROM information_schema.TRIGGERS "
                        "WHERE TRIGGER_SCHEMA=DATABASE()"
                    )
                ).scalars().all()
            )
        assert {"trg_movinv_validar_origen_ins", "trg_movinv_validar_origen_upd"} <= triggers

    def test_indices_consultas_frecuentes(self, app_context):
        esperados = {
            "productos": {"idx_productos_categoria", "idx_productos_proveedor", "uq_productos_sku"},
            "compras": {"idx_compras_proveedor", "uq_compras_proveedor_factura"},
            "ventas": {"idx_ventas_cliente", "uq_ventas_numero_factura"},
            "auditoria": {"idx_auditoria_modulo_fecha", "idx_auditoria_accion_fecha"},
        }
        with app_context["Session"]() as db:
            for tabla, indices in esperados.items():
                rows = set(
                    db.execute(
                        text(
                            "SELECT INDEX_NAME FROM information_schema.STATISTICS "
                            "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:tabla"
                        ),
                        {"tabla": tabla},
                    ).scalars().all()
                )
                faltan = indices - rows
                assert not faltan, f"Faltan índices en {tabla}: {faltan}"


class TestRestriccionesSQL:
    def test_sku_unico(self, app_context, producto):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,"
                "precio_compra,precio_venta,stock_actual,stock_minimo) "
                "VALUES (1,1,:sku,'Duplicado','Marca',1,2,0,0)",
                {"sku": producto["sku"]},
            )
        assert "Duplicate" in str(error) or "1062" in str(error)

    def test_nit_unico(self, app_context):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "INSERT INTO proveedores (nit,razon_social) VALUES ('900000001-1','Duplicado')",
            )
        assert "Duplicate" in str(error) or "1062" in str(error)

    def test_email_usuario_unico(self, app_context):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "INSERT INTO usuarios (nombre,apellido,email,password_hash,rol) "
                "VALUES ('A','B','admin@techstore.com','x','vendedor')",
            )
        assert "Duplicate" in str(error) or "1062" in str(error)

    def test_factura_venta_unica(self, app_context, producto):
        with app_context["Session"]() as db:
            db.execute(
                text(
                    "INSERT INTO ventas (id_cliente,id_usuario,numero_factura,total) "
                    "VALUES (1,2,'FV-UNICA',100)"
                )
            )
            db.commit()
            error = _sql_error(
                db,
                "INSERT INTO ventas (id_cliente,id_usuario,numero_factura,total) "
                "VALUES (1,2,'FV-UNICA',100)",
            )
        assert "Duplicate" in str(error) or "1062" in str(error)

    def test_fk_producto_categoria(self, app_context):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,"
                "precio_compra,precio_venta) VALUES (999,1,'FK-CAT','Producto','M',1,2)",
            )
        assert "foreign key" in str(error).lower() or "1452" in str(error)

    def test_fk_producto_proveedor(self, app_context):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,"
                "precio_compra,precio_venta) VALUES (1,999,'FK-PROV','Producto','M',1,2)",
            )
        assert "foreign key" in str(error).lower() or "1452" in str(error)

    def test_proveedor_producto_no_nulo(self, app_context):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,"
                "precio_compra,precio_venta) VALUES (1,NULL,'SIN-PROV','Producto','M',1,2)",
            )
        assert "cannot be null" in str(error).lower() or "1048" in str(error)

    @pytest.mark.parametrize(
        "sql",
        [
            "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,precio_compra,precio_venta) VALUES (1,1,'CHK-1','P','M',-1,2)",
            "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,precio_compra,precio_venta) VALUES (1,1,'CHK-2','P','M',1,-2)",
            "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,precio_compra,precio_venta) VALUES (1,1,'CHK-3','P','M',10,2)",
            "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,precio_compra,precio_venta,stock_actual) VALUES (1,1,'CHK-4','P','M',1,2,-1)",
            "INSERT INTO productos (id_categoria,id_proveedor,sku,nombre,marca,precio_compra,precio_venta,stock_minimo) VALUES (1,1,'CHK-5','P','M',1,2,-1)",
        ],
    )
    def test_checks_productos(self, app_context, sql):
        with app_context["Session"]() as db:
            error = _sql_error(db, sql)
        assert "check" in str(error).lower() or "3819" in str(error) or "4025" in str(error)

    def test_check_stock_no_negativo_en_update(self, app_context, producto):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "UPDATE productos SET stock_actual=-1 WHERE id_producto=:id",
                {"id": producto["id_producto"]},
            )
        assert "check" in str(error).lower() or "3819" in str(error) or "4025" in str(error)

    def test_check_cantidad_y_precio_compra(self, app_context, producto):
        with app_context["Session"]() as db:
            db.execute(
                text(
                    "INSERT INTO compras (id_proveedor,id_usuario,numero_factura) "
                    "VALUES (1,3,'FC-CHK')"
                )
            )
            db.commit()
            id_compra = db.execute(text("SELECT id_compra FROM compras WHERE numero_factura='FC-CHK'")).scalar()
            for cantidad, precio in ((0, 100), (-1, 100), (1, -1)):
                error = _sql_error(
                    db,
                    "INSERT INTO detalle_compras (id_compra,id_producto,cantidad,precio_unitario) "
                    "VALUES (:c,:p,:cantidad,:precio)",
                    {"c": id_compra, "p": producto["id_producto"], "cantidad": cantidad, "precio": precio},
                )
                assert (
                    "check" in str(error).lower()
                    or "3819" in str(error)
                    or "4025" in str(error)
                    or "1264" in str(error)  # INT UNSIGNED rechaza negativos.
                )

    def test_columnas_generadas_subtotal(self, app_context, producto):
        with app_context["Session"]() as db:
            db.execute(
                text(
                    "INSERT INTO compras (id_proveedor,id_usuario,numero_factura,subtotal,total) "
                    "VALUES (1,3,'FC-GEN',0,0)"
                )
            )
            id_compra = db.execute(text("SELECT id_compra FROM compras WHERE numero_factura='FC-GEN'")).scalar()
            db.execute(
                text(
                    "INSERT INTO detalle_compras (id_compra,id_producto,cantidad,precio_unitario,costo_unitario) "
                    "VALUES (:c,:p,3,123.45,123.45)"
                ),
                {"c": id_compra, "p": producto["id_producto"]},
            )
            db.execute(
                text(
                    "INSERT INTO ventas (id_cliente,id_usuario,numero_factura,total) "
                    "VALUES (1,2,'FV-GEN',0)"
                )
            )
            id_venta = db.execute(text("SELECT id_venta FROM ventas WHERE numero_factura='FV-GEN'")).scalar()
            db.execute(
                text(
                    "INSERT INTO detalle_ventas (id_venta,id_producto,cantidad,precio_unitario,costo_unitario,descuento) "
                    "VALUES (:v,:p,2,1000,700,50)"
                ),
                {"v": id_venta, "p": producto["id_producto"]},
            )
            db.commit()
            subtotal_compra = db.execute(
                text("SELECT subtotal FROM detalle_compras WHERE id_compra=:c"), {"c": id_compra}
            ).scalar()
            subtotal_venta = db.execute(
                text("SELECT subtotal FROM detalle_ventas WHERE id_venta=:v"), {"v": id_venta}
            ).scalar()
        assert subtotal_compra == Decimal("370.35")
        assert subtotal_venta == Decimal("1950.00")

    def test_trigger_impide_movimiento_compra_y_venta(self, app_context, producto):
        with app_context["Session"]() as db:
            db.execute(
                text(
                    "INSERT INTO compras (id_proveedor,id_usuario,numero_factura) "
                    "VALUES (1,3,'FC-TRG')"
                )
            )
            db.execute(
                text(
                    "INSERT INTO ventas (id_cliente,id_usuario,numero_factura) "
                    "VALUES (1,2,'FV-TRG')"
                )
            )
            db.commit()
            id_compra = db.execute(text("SELECT id_compra FROM compras WHERE numero_factura='FC-TRG'")).scalar()
            id_venta = db.execute(text("SELECT id_venta FROM ventas WHERE numero_factura='FV-TRG'")).scalar()
            error = _sql_error(
                db,
                "INSERT INTO movimientos_inventario (id_producto,id_usuario,id_compra,id_venta,"
                "tipo_movimiento,cantidad,stock_anterior,stock_nuevo) "
                "VALUES (:p,1,:c,:v,'entrada_compra',1,0,1)",
                {"p": producto["id_producto"], "c": id_compra, "v": id_venta},
            )
        assert "simultaneamente" in str(error).lower() or "1644" in str(error)

    def test_fk_impide_eliminar_categoria_con_producto(self, app_context, producto):
        with app_context["Session"]() as db:
            error = _sql_error(db, "DELETE FROM categorias WHERE id_categoria=1")
        assert "foreign key" in str(error).lower() or "1451" in str(error)

    def test_fk_impide_eliminar_producto_con_movimiento(self, app_context, producto):
        with app_context["Session"]() as db:
            error = _sql_error(
                db,
                "DELETE FROM productos WHERE id_producto=:id",
                {"id": producto["id_producto"]},
            )
        assert "foreign key" in str(error).lower() or "1451" in str(error)


class TestMigracionIdempotente:
    def test_repetir_migracion_no_duplica_objetos(self, sql_runner):
        first = sql_runner(
            MIGRATION.read_text(encoding="utf-8").replace("USE techstore_db;", f"USE {os.environ['DB_NAME']};"),
            timeout=180,
        )
        second = sql_runner(
            MIGRATION.read_text(encoding="utf-8").replace("USE techstore_db;", f"USE {os.environ['DB_NAME']};"),
            timeout=180,
        )
        assert "ya existe" in first or "ya es" in first
        assert "ya existe" in second or "ya es" in second

    def test_migracion_sobre_esquema_antiguo(self, sql_runner, tmp_path):
        """Recrea el caso real: compra pactada a 2500 con costo actual 2000."""
        db_name = f"{os.environ['DB_NAME']}_old"
        old_sql = f"""
DROP DATABASE IF EXISTS {db_name};
CREATE DATABASE {db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE {db_name};
CREATE TABLE usuarios (
 id_usuario INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 nombre VARCHAR(100) NOT NULL, apellido VARCHAR(100) NOT NULL,
 email VARCHAR(150) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL,
 rol ENUM('administrador','vendedor','bodeguero') NOT NULL DEFAULT 'vendedor',
 estado ENUM('activo','inactivo') NOT NULL DEFAULT 'activo'
) ENGINE=InnoDB;
CREATE TABLE categorias (
 id_categoria INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 nombre VARCHAR(80) NOT NULL UNIQUE,
 estado ENUM('activa','inactiva') NOT NULL DEFAULT 'activa'
) ENGINE=InnoDB;
CREATE TABLE proveedores (
 id_proveedor INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 nit VARCHAR(30) NOT NULL UNIQUE, razon_social VARCHAR(150) NOT NULL,
 nombre_contacto VARCHAR(120) NULL, telefono VARCHAR(25) NULL,
 email VARCHAR(150) NULL, direccion VARCHAR(200) NULL, ciudad VARCHAR(80) NULL,
 estado ENUM('activo','inactivo') NOT NULL DEFAULT 'activo'
) ENGINE=InnoDB;
CREATE TABLE clientes (
 id_cliente INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 tipo_documento ENUM('CC','CE','NIT','PASAPORTE') NOT NULL DEFAULT 'CC',
 numero_documento VARCHAR(30) NOT NULL, nombre VARCHAR(100) NOT NULL,
 apellido VARCHAR(100) NOT NULL, email VARCHAR(150) NULL,
 estado ENUM('activo','inactivo') NOT NULL DEFAULT 'activo',
 UNIQUE KEY uq_cliente_doc (tipo_documento, numero_documento)
) ENGINE=InnoDB;
CREATE TABLE productos (
 id_producto INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 id_categoria INT UNSIGNED NOT NULL,
 sku VARCHAR(50) NOT NULL UNIQUE, nombre VARCHAR(150) NOT NULL,
 marca VARCHAR(80) NOT NULL, descripcion TEXT NULL,
 precio_compra DECIMAL(12,2) NOT NULL, precio_venta DECIMAL(12,2) NOT NULL,
 stock_actual INT NOT NULL DEFAULT 0, stock_minimo INT NOT NULL DEFAULT 5,
 estado ENUM('activo','inactivo') NOT NULL DEFAULT 'activo',
 CONSTRAINT fk_old_prod_cat FOREIGN KEY (id_categoria) REFERENCES categorias(id_categoria)
) ENGINE=InnoDB;
CREATE TABLE compras (
 id_compra INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 id_proveedor INT UNSIGNED NOT NULL, id_usuario INT UNSIGNED NOT NULL,
 numero_factura VARCHAR(50) NOT NULL, fecha_compra DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 subtotal DECIMAL(14,2) NOT NULL DEFAULT 0, impuesto DECIMAL(14,2) NOT NULL DEFAULT 0,
 total DECIMAL(14,2) NOT NULL DEFAULT 0,
 estado ENUM('pendiente','recibida','anulada') NOT NULL DEFAULT 'pendiente',
 observaciones VARCHAR(255) NULL,
 CONSTRAINT fk_old_comp_prov FOREIGN KEY (id_proveedor) REFERENCES proveedores(id_proveedor),
 CONSTRAINT fk_old_comp_user FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
) ENGINE=InnoDB;
CREATE TABLE detalle_compras (
 id_detalle_compra INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 id_compra INT UNSIGNED NOT NULL, id_producto INT UNSIGNED NOT NULL,
 cantidad INT UNSIGNED NOT NULL, precio_unitario DECIMAL(12,2) NOT NULL,
 subtotal DECIMAL(14,2) GENERATED ALWAYS AS (cantidad*precio_unitario) STORED,
 CONSTRAINT fk_old_dc_comp FOREIGN KEY (id_compra) REFERENCES compras(id_compra),
 CONSTRAINT fk_old_dc_prod FOREIGN KEY (id_producto) REFERENCES productos(id_producto)
) ENGINE=InnoDB;
CREATE TABLE ventas (
 id_venta INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 id_cliente INT UNSIGNED NOT NULL, id_usuario INT UNSIGNED NOT NULL,
 numero_factura VARCHAR(50) NOT NULL UNIQUE, fecha_venta DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
 metodo_pago ENUM('efectivo','tarjeta','transferencia','pse') NOT NULL DEFAULT 'efectivo',
 subtotal DECIMAL(14,2) NOT NULL DEFAULT 0, impuesto DECIMAL(14,2) NOT NULL DEFAULT 0,
 descuento_total DECIMAL(14,2) NOT NULL DEFAULT 0, total DECIMAL(14,2) NOT NULL DEFAULT 0,
 estado ENUM('pendiente','pagada','anulada') NOT NULL DEFAULT 'pagada',
 observaciones VARCHAR(255) NULL,
 CONSTRAINT fk_old_ven_cli FOREIGN KEY (id_cliente) REFERENCES clientes(id_cliente),
 CONSTRAINT fk_old_ven_user FOREIGN KEY (id_usuario) REFERENCES usuarios(id_usuario)
) ENGINE=InnoDB;
CREATE TABLE detalle_ventas (
 id_detalle_venta INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
 id_venta INT UNSIGNED NOT NULL, id_producto INT UNSIGNED NOT NULL,
 cantidad INT UNSIGNED NOT NULL, precio_unitario DECIMAL(12,2) NOT NULL,
 descuento DECIMAL(12,2) NOT NULL DEFAULT 0,
 subtotal DECIMAL(14,2) GENERATED ALWAYS AS (cantidad*precio_unitario-descuento) STORED,
 CONSTRAINT fk_old_dv_ven FOREIGN KEY (id_venta) REFERENCES ventas(id_venta),
 CONSTRAINT fk_old_dv_prod FOREIGN KEY (id_producto) REFERENCES productos(id_producto)
) ENGINE=InnoDB;
INSERT INTO usuarios (id_usuario,nombre,apellido,email,password_hash,rol) VALUES
 (1,'Admin','Test','admin@old.test','x','administrador');
INSERT INTO categorias (id_categoria,nombre) VALUES (1,'General');
INSERT INTO proveedores (id_proveedor,nit,razon_social) VALUES
 (1,'900123456-1','Distribuidora Andina S.A.S.'),
 (2,'900987654-2','TecnoImport Ltda.'),
 (3,'901555333-3','GlobalTech Colombia');
INSERT INTO clientes (id_cliente,numero_documento,nombre,apellido) VALUES
 (1,'100','Cliente','Antiguo');
INSERT INTO productos (id_producto,id_categoria,sku,nombre,marca,precio_compra,precio_venta,stock_actual) VALUES
 (1,1,'POR-LEN-001','Portatil Lenovo','Lenovo',2000000,2500000,10),
 (2,1,'PER-MOU-002','Mouse','Logitech',35000,55000,20),
 (3,1,'CUSTOM-001','Producto sin compra','Generico',100,200,5);
INSERT INTO compras (id_compra,id_proveedor,id_usuario,numero_factura,fecha_compra,subtotal,total,estado) VALUES
 (1,2,1,'FC-OLD', '2026-01-01 10:00:00',2500000,2500000,'recibida');
INSERT INTO detalle_compras (id_compra,id_producto,cantidad,precio_unitario) VALUES
 (1,1,1,2500000);
INSERT INTO ventas (id_venta,id_cliente,id_usuario,numero_factura,fecha_venta,total,estado) VALUES
 (1,1,1,'FV-OLD','2026-01-02 10:00:00',3000000,'pagada');
INSERT INTO detalle_ventas (id_venta,id_producto,cantidad,precio_unitario) VALUES
 (1,1,1,3000000);
"""
        try:
            sql_runner(old_sql, timeout=120)
            migration = MIGRATION.read_text(encoding="utf-8").replace(
                "USE techstore_db;", f"USE {db_name};"
            )
            first = sql_runner(migration, timeout=180)
            second = sql_runner(migration, timeout=180)
            assert "ya existe" in second or "ya es" in second
            result = sql_runner(
                f"SELECT CONCAT_WS('|',"
                f"(SELECT costo_unitario FROM {db_name}.detalle_compras WHERE id_compra=1),"
                f"(SELECT costo_unitario FROM {db_name}.detalle_ventas WHERE id_venta=1),"
                f"(SELECT pr.razon_social FROM {db_name}.productos p JOIN {db_name}.proveedores pr ON pr.id_proveedor=p.id_proveedor WHERE p.id_producto=1),"
                f"(SELECT pr.razon_social FROM {db_name}.productos p JOIN {db_name}.proveedores pr ON pr.id_proveedor=p.id_proveedor WHERE p.id_producto=2),"
                f"(SELECT pr.nit FROM {db_name}.productos p JOIN {db_name}.proveedores pr ON pr.id_proveedor=p.id_proveedor WHERE p.id_producto=3),"
                f"(SELECT COUNT(*) FROM {db_name}.productos WHERE id_proveedor IS NULL));",
                timeout=60,
            ).strip().splitlines()[-1]
            costo_compra, costo_venta, prov1, prov2, prov3, sin_proveedor = result.split("|")
            # La compra se pactó a 2.500.000 aunque el catálogo dijera 2.000.000.
            assert Decimal(costo_compra) == Decimal("2500000.00")
            assert Decimal(costo_venta) == Decimal("2000000.00")
            assert prov1 == "TecnoImport Ltda."
            assert prov2 == "Distribuidora Andina S.A.S."
            assert prov3 == "MIGRACION-SIN-PROVEEDOR"
            assert sin_proveedor == "0"
        finally:
            sql_runner(f"DROP DATABASE IF EXISTS {db_name};", timeout=60)


class TestRetoIntegrador:
    def test_reto_completo(self, api, tokens):
        productos_def = [
            ("RETO-PORTATIL", "Portatil", 2_000_000, 2_500_000, 10, 2, 8),
            ("RETO-MOUSE", "Mouse inalambrico", 35_000, 55_000, 20, 3, 17),
            ("RETO-TECLADO", "Teclado mecanico", 120_000, 180_000, 15, 1, 14),
            ("RETO-MONITOR", "Monitor", 650_000, 850_000, 8, 2, 6),
        ]
        creados = []
        for sku, nombre, compra, venta, _, _, _ in productos_def:
            response = api.post(
                "/api/v1/productos/",
                headers=tokens.admin_h,
                json={
                    "id_categoria": 1,
                    "id_proveedor": 1,
                    "sku": sku,
                    "nombre": nombre,
                    "marca": "Reto",
                    "precio_compra": compra,
                    "precio_venta": venta,
                    "stock_minimo": 2,
                },
            )
            assert response.status_code == 201, response.text
            creados.append(response.json())

        compra_response = api.post(
            "/api/v1/compras/",
            headers=tokens.bodeguero_h,
            json={
                "id_proveedor": 1,
                "numero_factura": "FC-RETO-INTEGRADOR-001",
                "impuesto_porcentaje": 0,
                "estado": "recibida",
                "detalles": [
                    {
                        "id_producto": prod["id_producto"],
                        "cantidad": cantidad,
                        "precio_unitario": precio_compra,
                    }
                    for prod, (_, _, precio_compra, _, cantidad, _, _) in zip(creados, productos_def)
                ],
            },
        )
        assert compra_response.status_code == 201, compra_response.text
        compra = compra_response.json()
        assert compra["subtotal"] == "27700000.00"
        assert compra["impuesto"] == "0.00"
        assert compra["total"] == "27700000.00"
        assert len(compra["detalles"]) == 4

        ventas_esperadas = [5_000_000, 165_000, 180_000, 1_700_000]
        ventas = []
        for index, (prod, (_, _, _, precio_venta, _, cantidad_venta, _)) in enumerate(
            zip(creados, productos_def)
        ):
            response = api.post(
                "/api/v1/ventas/",
                headers=tokens.vendedor_h,
                json={
                    "id_cliente": 1,
                    "numero_factura": f"FV-RETO-INTEGRADOR-{index + 1:03d}",
                    "impuesto_porcentaje": 0,
                    "detalles": [
                        {
                            "id_producto": prod["id_producto"],
                            "cantidad": cantidad_venta,
                            "precio_unitario": precio_venta,
                        }
                    ],
                },
            )
            assert response.status_code == 201, response.text
            venta = response.json()
            assert venta["total"] == f"{ventas_esperadas[index]}.00"
            ventas.append(venta)

        for prod, (_, _, _, _, _, _, stock_esperado) in zip(creados, productos_def):
            response = api.get(
                f"/api/v1/productos/{prod['id_producto']}/existencias",
                headers=tokens.admin_h,
            )
            assert response.status_code == 200
            assert response.json()["stock_actual"] == stock_esperado

        resumen = api.get(
            "/api/v1/reportes/resumen-financiero", headers=tokens.admin_h
        )
        assert resumen.status_code == 200
        body = resumen.json()
        assert body["valor_total_compras"] == 27_700_000
        assert body["ingresos_por_ventas"] == 7_045_000
        assert body["costo_productos_vendidos"] == 5_525_000
        assert body["utilidad_bruta"] == 1_520_000

        auditoria = api.get(
            "/api/v1/auditoria/?modulo=ventas&accion=INSERT&limite=20",
            headers=tokens.admin_h,
        )
        assert auditoria.status_code == 200
        assert len(auditoria.json()) == 4
        assert all(e["usuario_email"] == "vendedor@techstore.com" for e in auditoria.json())

        compra_audit = api.get(
            "/api/v1/auditoria/?modulo=compras&accion=INSERT&limite=20",
            headers=tokens.admin_h,
        )
        assert compra_audit.status_code == 200
        assert len(compra_audit.json()) == 1
        assert compra_audit.json()[0]["usuario_email"] == "bodega@techstore.com"

        kardex = api.get(
            "/api/v1/inventario/movimientos?limite=50", headers=tokens.admin_h
        )
        assert kardex.status_code == 200
        tipos = [m["tipo_movimiento"] for m in kardex.json()]
        assert tipos.count("entrada_compra") == 4
        assert tipos.count("salida_venta") == 4
