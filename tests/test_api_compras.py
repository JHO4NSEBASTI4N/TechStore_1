"""Pruebas de compras: transacciones, recepción, costos históricos y anulación."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.models.auditoria import Auditoria
from app.models.compra import Compra, DetalleCompra
from app.models.movimiento_inventario import MovimientoInventario
from app.models.producto import Producto


def uid() -> str:
    return uuid.uuid4().hex[:8].upper()


def compra_payload(producto_id: int, **overrides):
    payload = {
        "id_proveedor": 1,
        "numero_factura": f"FC-{uid()}",
        "impuesto_porcentaje": 0,
        "estado": "recibida",
        "detalles": [
            {"id_producto": producto_id, "cantidad": 5, "precio_unitario": 1000}
        ],
    }
    payload.update(overrides)
    return payload


class TestRegistrarCompra:
    def test_compra_recibida_actualiza_stock(self, api, tokens, producto):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"]),
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["estado"] == "recibida"
        assert body["subtotal"] == "5000.00"
        assert body["impuesto"] == "0.00"
        assert body["total"] == "5000.00"
        assert body["proveedor_nombre"] == "Proveedor Uno"
        assert body["usuario_nombre"]
        assert len(body["detalles"]) == 1
        assert body["detalles"][0]["costo_unitario"] == "1000.00"
        assert body["detalles"][0]["subtotal"] == "5000.00"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 15

    def test_compra_recibida_con_impuesto(self, api, tokens, producto):
        payload = compra_payload(
            producto["id_producto"],
            impuesto_porcentaje=19,
            detalles=[{"id_producto": producto["id_producto"], "cantidad": 2, "precio_unitario": 1000}],
        )
        response = api.post("/api/v1/compras/", headers=tokens.admin_h, json=payload)
        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == "2000.00"
        assert body["impuesto"] == "380.00"
        assert body["total"] == "2380.00"

    def test_compra_pendiente_no_mueve_stock_ni_genera_kardex(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], estado="pendiente"),
        )
        assert response.status_code == 201
        assert response.json()["estado"] == "pendiente"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10
        with app_context["Session"]() as db:
            assert db.query(MovimientoInventario).filter_by(
                id_compra=response.json()["id_compra"]
            ).count() == 0

    def test_compra_guarda_costo_pactado_distinto_del_catalogo(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 2, "precio_unitario": 777.77}],
            ),
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            detalle = db.query(DetalleCompra).filter_by(id_compra=response.json()["id_compra"]).one()
            assert detalle.precio_unitario == Decimal("777.77")
            assert detalle.costo_unitario == Decimal("777.77")
            prod = db.query(Producto).filter_by(id_producto=producto["id_producto"]).one()
            assert prod.precio_compra == Decimal("777.77")

    def test_compra_no_baja_precio_compra_si_supera_venta(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 1, "precio_unitario": 9999}],
            ),
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            prod = db.query(Producto).filter_by(id_producto=producto["id_producto"]).one()
            assert prod.precio_compra == Decimal("1000.00")

    def test_compra_redondea_totales(self, api, tokens, producto):
        payload = compra_payload(
            producto["id_producto"],
            impuesto_porcentaje=19,
            detalles=[{"id_producto": producto["id_producto"], "cantidad": 3, "precio_unitario": 333.335}],
        )
        response = api.post("/api/v1/compras/", headers=tokens.admin_h, json=payload)
        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == "1000.02"
        assert body["impuesto"] == "190.00"
        assert body["total"] == "1190.02"

    def test_compra_kardex_y_auditoria(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.bodeguero_h,
            json=compra_payload(producto["id_producto"]),
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            mov = db.query(MovimientoInventario).filter_by(id_compra=response.json()["id_compra"]).one()
            assert mov.tipo_movimiento == "entrada_compra"
            assert mov.stock_anterior == 10
            assert mov.stock_nuevo == 15
            assert mov.id_usuario == 3
            evento = db.query(Auditoria).filter_by(
                modulo="compras", registro_id=str(response.json()["id_compra"]), accion="INSERT"
            ).one()
            assert evento is not None
            assert evento.id_usuario == 3

    def test_factura_duplicada_mismo_proveedor_409(self, api, tokens, producto):
        payload = compra_payload(producto["id_producto"], numero_factura="FC-DUPLICADA")
        assert api.post("/api/v1/compras/", headers=tokens.admin_h, json=payload).status_code == 201
        response = api.post("/api/v1/compras/", headers=tokens.admin_h, json=payload)
        assert response.status_code == 409
        assert "factura" in response.json()["detail"].lower()

    def test_misma_factura_distinto_proveedor_ok(self, api, tokens, producto):
        p1 = compra_payload(producto["id_producto"], numero_factura="FC-MISMA", id_proveedor=1)
        p2 = compra_payload(producto["id_producto"], numero_factura="FC-MISMA", id_proveedor=2)
        assert api.post("/api/v1/compras/", headers=tokens.admin_h, json=p1).status_code == 201
        assert api.post("/api/v1/compras/", headers=tokens.admin_h, json=p2).status_code == 201

    def test_productos_repetidos_400_y_rollback(self, api, tokens, producto):
        payload = compra_payload(
            producto["id_producto"],
            detalles=[
                {"id_producto": producto["id_producto"], "cantidad": 1, "precio_unitario": 100},
                {"id_producto": producto["id_producto"], "cantidad": 2, "precio_unitario": 200},
            ],
        )
        response = api.post("/api/v1/compras/", headers=tokens.admin_h, json=payload)
        assert response.status_code == 400
        assert "repetidos" in response.json()["detail"]
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_proveedor_inexistente_404(self, api, tokens, producto):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], id_proveedor=99999),
        )
        assert response.status_code == 404

    def test_proveedor_inactivo_404(self, api, tokens, producto):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], id_proveedor=3),
        )
        assert response.status_code == 404

    def test_producto_inexistente_404(self, api, tokens):
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(99999),
        )
        assert response.status_code == 404

    def test_producto_inactivo_400_y_rollback(self, api, tokens, producto):
        api.patch(
            f"/api/v1/productos/{producto['id_producto']}/desactivar",
            headers=tokens.admin_h,
        )
        response = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"]),
        )
        assert response.status_code == 400
        assert "inactivo" in response.json()["detail"]

    @pytest.mark.parametrize(
        "override",
        [
            {"numero_factura": "F"},
            {"numero_factura": "X" * 51},
            {"impuesto_porcentaje": -1},
            {"impuesto_porcentaje": 101},
            {"detalles": []},
            {"detalles": [{"id_producto": 1, "cantidad": 0, "precio_unitario": 100}]},
            {"detalles": [{"id_producto": 1, "cantidad": 1, "precio_unitario": -1}]},
        ],
    )
    def test_payload_invalido_422(self, api, tokens, producto, override):
        payload = compra_payload(producto["id_producto"])
        payload.update(override)
        response = api.post("/api/v1/compras/", headers=tokens.admin_h, json=payload)
        assert response.status_code == 422

    def test_roles_compras(self, api, tokens, producto):
        payload = compra_payload(producto["id_producto"])
        assert api.post("/api/v1/compras/", headers=tokens.vendedor_h, json=payload).status_code == 403
        assert api.get("/api/v1/compras/", headers=tokens.vendedor_h).status_code == 403
        assert api.post("/api/v1/compras/", headers=tokens.bodeguero_h, json=payload).status_code == 201


class TestListarObtenerCompras:
    def test_listar_compras(self, api, tokens, producto):
        api.post("/api/v1/compras/", headers=tokens.admin_h, json=compra_payload(producto["id_producto"]))
        response = api.get("/api/v1/compras/", headers=tokens.bodeguero_h)
        assert response.status_code == 200
        assert len(response.json()) == 1

    def test_obtener_compra_con_detalles(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/", headers=tokens.admin_h, json=compra_payload(producto["id_producto"])
        ).json()
        response = api.get(f"/api/v1/compras/{created['id_compra']}", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["detalles"][0]["producto_sku"] == producto["sku"]

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/compras/99999", headers=tokens.admin_h).status_code == 404

    def test_filtros_compras(self, api, tokens, producto):
        api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], estado="pendiente", id_proveedor=1),
        )
        api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], estado="recibida", id_proveedor=2),
        )
        pendientes = api.get("/api/v1/compras/?estado=pendiente", headers=tokens.admin_h)
        assert len(pendientes.json()) == 1
        assert pendientes.json()[0]["estado"] == "pendiente"
        proveedor = api.get("/api/v1/compras/?id_proveedor=2", headers=tokens.admin_h)
        assert len(proveedor.json()) == 1
        assert proveedor.json()[0]["id_proveedor"] == 2

    def test_filtro_estado_invalido_422(self, api, tokens):
        assert api.get("/api/v1/compras/?estado=invalido", headers=tokens.admin_h).status_code == 422


class TestRecibirCompra:
    def test_recibir_pendiente_suma_stock_y_congela_costo(self, api, tokens, producto, app_context):
        created = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(
                producto["id_producto"],
                estado="pendiente",
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 4, "precio_unitario": 888.88}],
            ),
        ).json()
        response = api.patch(
            f"/api/v1/compras/{created['id_compra']}/recibir", headers=tokens.bodeguero_h
        )
        assert response.status_code == 200
        body = response.json()
        assert body["estado"] == "recibida"
        assert body["detalles"][0]["costo_unitario"] == "888.88"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 14
        with app_context["Session"]() as db:
            mov = db.query(MovimientoInventario).filter_by(id_compra=created["id_compra"]).one()
            assert mov.stock_anterior == 10
            assert mov.stock_nuevo == 14
            evento = db.query(Auditoria).filter_by(
                modulo="compras", registro_id=str(created["id_compra"]), accion="UPDATE"
            ).first()
            assert evento is not None

    def test_recibir_dos_veces_400_y_no_duplica_stock(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], estado="pendiente"),
        ).json()
        assert api.patch(
            f"/api/v1/compras/{created['id_compra']}/recibir", headers=tokens.admin_h
        ).status_code == 200
        response = api.patch(
            f"/api/v1/compras/{created['id_compra']}/recibir", headers=tokens.admin_h
        )
        assert response.status_code == 400
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 15

    def test_recibir_inexistente_404(self, api, tokens):
        assert api.patch("/api/v1/compras/99999/recibir", headers=tokens.admin_h).status_code == 404

    def test_vendedor_no_recibe(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], estado="pendiente"),
        ).json()
        assert api.patch(
            f"/api/v1/compras/{created['id_compra']}/recibir", headers=tokens.vendedor_h
        ).status_code == 403


class TestAnularCompra:
    def test_anular_compra_pendiente_no_mueve_stock(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(producto["id_producto"], estado="pendiente"),
        ).json()
        response = api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.admin_h
        )
        assert response.status_code == 200
        assert response.json()["estado"] == "anulada"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_anular_compra_recibida_revierte_stock(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/", headers=tokens.admin_h, json=compra_payload(producto["id_producto"])
        ).json()
        response = api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.admin_h
        )
        assert response.status_code == 200
        assert response.json()["estado"] == "anulada"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_anular_dos_veces_400(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/", headers=tokens.admin_h, json=compra_payload(producto["id_producto"])
        ).json()
        assert api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.admin_h
        ).status_code == 200
        assert api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.admin_h
        ).status_code == 400

    def test_anular_sin_stock_para_revertir_400_y_conserva(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json=compra_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 5, "precio_unitario": 1000}],
            ),
        ).json()
        venta = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json={
                "id_cliente": 1,
                "detalles": [{"id_producto": producto["id_producto"], "cantidad": 12}],
            },
        )
        assert venta.status_code == 201, venta.text
        response = api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.admin_h
        )
        assert response.status_code == 400
        assert "stock" in response.json()["detail"].lower()
        assert api.get(
            f"/api/v1/compras/{created['id_compra']}", headers=tokens.admin_h
        ).json()["estado"] == "recibida"

    def test_anular_inexistente_404(self, api, tokens):
        assert api.patch("/api/v1/compras/99999/anular", headers=tokens.admin_h).status_code == 404

    def test_bodeguero_no_anula(self, api, tokens, producto):
        created = api.post(
            "/api/v1/compras/", headers=tokens.admin_h, json=compra_payload(producto["id_producto"])
        ).json()
        assert api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.bodeguero_h
        ).status_code == 403

    def test_anular_registra_auditoria(self, api, tokens, producto, app_context):
        created = api.post(
            "/api/v1/compras/", headers=tokens.admin_h, json=compra_payload(producto["id_producto"])
        ).json()
        assert api.patch(
            f"/api/v1/compras/{created['id_compra']}/anular", headers=tokens.admin_h
        ).status_code == 200
        with app_context["Session"]() as db:
            evento = (
                db.query(Auditoria)
                .filter_by(modulo="compras", registro_id=str(created["id_compra"]), accion="UPDATE")
                .order_by(Auditoria.id_auditoria.desc())
                .first()
            )
            assert evento is not None
            assert "anulada" in (evento.datos_nuevos or "")
