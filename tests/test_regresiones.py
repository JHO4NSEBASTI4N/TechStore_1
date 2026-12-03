"""Pruebas de regresión para las correcciones de TechStore.

Requisitos:
- Base de datos importada y claves inicializadas.
- Backend ejecutándose en http://127.0.0.1:8000 (o TECHSTORE_API_URL).
- Variables DB_* configuradas en el entorno o en backend/.env.

Ejecución: python tests/test_regresiones.py
"""

import os
import sys
import uuid
from decimal import Decimal
from pathlib import Path

import httpx

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.database.conexion import SessionLocal  # noqa: E402
from app.models.auditoria import Auditoria  # noqa: E402
from app.models.compra import DetalleCompra  # noqa: E402
from app.models.movimiento_inventario import MovimientoInventario  # noqa: E402
from app.models.venta import DetalleVenta  # noqa: E402

BASE = os.getenv("TECHSTORE_API_URL", "http://127.0.0.1:8000/api/v1")


class RegressionChecks:
    def __init__(self) -> None:
        self.client = httpx.Client(base_url=BASE, timeout=30)
        self.total = 0

    def check(self, condition: bool, message: str) -> None:
        if not condition:
            raise AssertionError(message)
        self.total += 1
        print(f"  [OK] {message}")

    def login(self, email: str, password: str) -> str:
        response = self.client.post(
            "/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 200, (response.status_code, response.text)
        return response.json()["access_token"]

    @staticmethod
    def auth(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def run(self) -> None:
        admin = self.login("admin@techstore.com", "Admin123*")
        vendedor = self.login("vendedor@techstore.com", "Vendedor123*")
        bodega = self.login("bodega@techstore.com", "Bodega123*")
        suffix = uuid.uuid4().hex[:8].upper()

        print("1) Cierre de sesión registrado en auditoría")
        response = self.client.post("/auth/logout", headers=self.auth(admin))
        self.check(response.status_code == 200, "logout responde 200")
        with SessionLocal() as db:
            evento = (
                db.query(Auditoria)
                .filter(Auditoria.accion == "LOGOUT")
                .order_by(Auditoria.id_auditoria.desc())
                .first()
            )
            self.check(
                evento is not None and evento.id_usuario == 1,
                "logout genera evento LOGOUT",
            )

        print("2) Stock inicial con movimiento de kardex")
        response = self.client.get(
            "/proveedores/?estado=activo", headers=self.auth(admin)
        )
        proveedor_id = response.json()[0]["id_proveedor"]
        response = self.client.get(
            "/categorias/?estado=activa", headers=self.auth(admin)
        )
        id_categoria = response.json()[0]["id_categoria"]
        response = self.client.post(
            "/productos/",
            headers=self.auth(admin),
            json={
                "id_categoria": id_categoria,
                "id_proveedor": proveedor_id,
                "sku": f"FIX-{suffix}",
                "nombre": f"Producto regresión {suffix}",
                "marca": "TechTest",
                "precio_compra": 1000,
                "precio_venta": 1500,
                "stock_minimo": 1,
                "estado": "activo",
            },
        )
        self.check(response.status_code == 201, "producto creado")
        id_producto = response.json()["id_producto"]
        self.check(
            response.json()["id_proveedor"] == proveedor_id
            and bool(response.json()["proveedor_nombre"]),
            "producto conserva y expone su proveedor",
        )
        self.check(
            response.json()["stock_actual"] == 0,
            "el producto nace sin existencias",
        )
        ajuste = self.client.post(
            "/inventario/ajustes",
            headers=self.auth(admin),
            json={
                "id_producto": id_producto,
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 4,
                "motivo": "Ingreso inicial de mercancía",
            },
        )
        self.check(ajuste.status_code == 201, "ajuste de entrada registrado")
        with SessionLocal() as db:
            movimiento = (
                db.query(MovimientoInventario)
                .filter(
                    MovimientoInventario.id_producto == id_producto,
                    MovimientoInventario.tipo_movimiento == "ajuste_positivo",
                )
                .first()
            )
            self.check(
                movimiento is not None
                and movimiento.stock_anterior == 0
                and movimiento.stock_nuevo == 4
                and movimiento.cantidad == 4,
                "la entrada inicial queda en kardex",
            )

        print("3) Edición directa de stock bloqueada")
        response = self.client.put(
            f"/productos/{id_producto}",
            headers=self.auth(admin),
            json={"stock_actual": 99},
        )
        self.check(
            response.status_code == 422,
            "cambio de stock por catálogo se rechaza (422)",
        )
        self.check(
            any(
                error.get("loc", [""])[-1] == "stock_actual"
                for error in response.json().get("detail", [])
            ),
            "el error señala el campo stock_actual",
        )
        response = self.client.put(
            f"/productos/{id_producto}",
            headers=self.auth(admin),
            json={"nombre": f"Producto regresión {suffix}"},
        )
        self.check(
            response.status_code == 200,
            "otros cambios del catálogo sí se pueden guardar",
        )

        print("4) Compra recibida, costo histórico y anulación trazable")
        response = self.client.get(
            "/proveedores/?estado=activo", headers=self.auth(admin)
        )
        proveedor = response.json()[0]
        response = self.client.post(
            "/compras/",
            headers=self.auth(bodega),
            json={
                "id_proveedor": proveedor["id_proveedor"],
                "numero_factura": f"FC-FIX-{suffix}",
                "impuesto_porcentaje": 19,
                "estado": "recibida",
                "detalles": [
                    {
                        "id_producto": id_producto,
                        "cantidad": 6,
                        "precio_unitario": 1100.555,
                    }
                ],
            },
        )
        self.check(response.status_code == 201, "compra registrada")
        compra = response.json()
        self.check(
            Decimal(str(compra["subtotal"])) == Decimal("6603.36"),
            "subtotal usa precio redondeado del detalle",
        )
        self.check(
            Decimal(str(compra["total"])) == Decimal("7858.00"),
            "total de compra consistente",
        )
        response = self.client.get(
            f"/productos/{id_producto}", headers=self.auth(admin)
        )
        self.check(response.json()["stock_actual"] == 10, "compra incrementa stock")
        with SessionLocal() as db:
            detalle = (
                db.query(DetalleCompra)
                .filter(DetalleCompra.id_compra == compra["id_compra"])
                .first()
            )
            self.check(
                detalle is not None
                and Decimal(detalle.costo_unitario) == Decimal("1100.56"),
                "detalle compra guarda el costo pactado en la compra",
            )

        response = self.client.patch(
            f"/compras/{compra['id_compra']}/anular", headers=self.auth(admin)
        )
        self.check(response.status_code == 200, "compra recibida se anula")
        self.check(response.json()["estado"] == "anulada", "compra queda anulada")
        response = self.client.get(
            f"/productos/{id_producto}", headers=self.auth(admin)
        )
        self.check(
            response.json()["stock_actual"] == 4,
            "anulación revierte stock",
        )
        with SessionLocal() as db:
            movimiento = (
                db.query(MovimientoInventario)
                .filter(
                    MovimientoInventario.id_producto == id_producto,
                    MovimientoInventario.id_compra == compra["id_compra"],
                    MovimientoInventario.tipo_movimiento == "ajuste_negativo",
                )
                .first()
            )
            self.check(
                movimiento is not None,
                "reversión de compra conserva id_compra",
            )

        print("5) Venta con costo congelado y anulación trazable")
        response = self.client.get(
            "/clientes/?estado=activo", headers=self.auth(admin)
        )
        cliente = response.json()[0]
        response = self.client.post(
            "/ventas/",
            headers=self.auth(vendedor),
            json={
                "id_cliente": cliente["id_cliente"],
                "metodo_pago": "efectivo",
                "impuesto_porcentaje": 0,
                "detalles": [
                    {"id_producto": id_producto, "cantidad": 2, "descuento": 0}
                ],
            },
        )
        self.check(response.status_code == 201, "venta registrada")
        venta = response.json()
        response = self.client.get(
            f"/productos/{id_producto}", headers=self.auth(admin)
        )
        self.check(response.json()["stock_actual"] == 2, "venta descuenta stock")
        with SessionLocal() as db:
            detalle = (
                db.query(DetalleVenta)
                .filter(DetalleVenta.id_venta == venta["id_venta"])
                .first()
            )
            self.check(
                detalle is not None and Decimal(detalle.costo_unitario) > 0,
                "detalle venta congela costo unitario",
            )
        response = self.client.patch(
            f"/ventas/{venta['id_venta']}/anular", headers=self.auth(admin)
        )
        self.check(response.status_code == 200, "venta se anula")
        response = self.client.get(
            f"/productos/{id_producto}", headers=self.auth(admin)
        )
        self.check(
            response.json()["stock_actual"] == 4,
            "anulación de venta reintegra stock",
        )
        with SessionLocal() as db:
            movimiento = (
                db.query(MovimientoInventario)
                .filter(
                    MovimientoInventario.id_producto == id_producto,
                    MovimientoInventario.id_venta == venta["id_venta"],
                    MovimientoInventario.tipo_movimiento == "devolucion",
                )
                .first()
            )
            self.check(
                movimiento is not None,
                "devolución de venta conserva id_venta",
            )

        print("6) Compra pendiente no mueve stock hasta recibirse")
        response = self.client.post(
            "/compras/",
            headers=self.auth(bodega),
            json={
                "id_proveedor": proveedor["id_proveedor"],
                "numero_factura": f"FC-PEND-{suffix}",
                "impuesto_porcentaje": 0,
                "estado": "pendiente",
                "detalles": [
                    {
                        "id_producto": id_producto,
                        "cantidad": 3,
                        "precio_unitario": 1000,
                    }
                ],
            },
        )
        self.check(response.status_code == 201, "compra pendiente creada")
        compra_pendiente = response.json()
        response = self.client.get(
            f"/productos/{id_producto}", headers=self.auth(admin)
        )
        self.check(
            response.json()["stock_actual"] == 4,
            "pendiente no altera stock",
        )
        response = self.client.patch(
            f"/compras/{compra_pendiente['id_compra']}/recibir",
            headers=self.auth(bodega),
        )
        self.check(response.status_code == 200, "compra pendiente recibida")
        response = self.client.get(
            f"/productos/{id_producto}", headers=self.auth(admin)
        )
        self.check(
            response.json()["stock_actual"] == 7,
            "recepción incrementa stock",
        )

        print("7) Producto inactivo rechazado en compra")
        response = self.client.patch(
            f"/productos/{id_producto}/desactivar", headers=self.auth(admin)
        )
        self.check(response.status_code == 200, "producto desactivado")
        response = self.client.post(
            "/compras/",
            headers=self.auth(bodega),
            json={
                "id_proveedor": proveedor["id_proveedor"],
                "numero_factura": f"FC-INACT-{suffix}",
                "estado": "recibida",
                "detalles": [
                    {
                        "id_producto": id_producto,
                        "cantidad": 1,
                        "precio_unitario": 1000,
                    }
                ],
            },
        )
        self.check(
            response.status_code == 400,
            "compra de producto inactivo devuelve 400",
        )

        print("8) Ajustes de inventario consistentes")
        response = self.client.post(
            "/inventario/ajustes",
            headers=self.auth(bodega),
            json={
                "id_producto": id_producto,
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 1,
                "motivo": "Prueba de regresión",
            },
        )
        self.check(response.status_code == 201, "ajuste creado")
        self.check(
            response.json()["id_producto"] == id_producto,
            "respuesta del ajuste corresponde al producto",
        )

        print("9) Reportes y exportaciones")
        for tipo in ("ventas", "compras", "top", "finanzas"):
            response = self.client.get(
                f"/reportes/exportar/excel?tipo={tipo}", headers=self.auth(admin)
            )
            self.check(
                response.status_code == 200
                and len(response.content) > 1000
                and response.headers["content-type"].startswith(
                    "application/vnd.openxmlformats-officedocument"
                ),
                f"Excel {tipo} generado",
            )
            response = self.client.get(
                f"/reportes/exportar/pdf?tipo={tipo}", headers=self.auth(admin)
            )
            self.check(
                response.status_code == 200
                and response.content.startswith(b"%PDF")
                and len(response.content) > 1000,
                f"PDF {tipo} generado",
            )

        print(f"\nTODAS LAS {self.total} VALIDACIONES ADICIONALES PASARON.")
        self.client.close()


if __name__ == "__main__":
    RegressionChecks().run()
