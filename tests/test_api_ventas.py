"""Pruebas de ventas: cálculos, stock, costo histórico, factura y anulación."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.models.auditoria import Auditoria
from app.models.movimiento_inventario import MovimientoInventario
from app.models.venta import DetalleVenta, Venta


def uid() -> str:
    return uuid.uuid4().hex[:8].upper()


def venta_payload(producto_id: int, **overrides):
    payload = {
        "id_cliente": 1,
        "numero_factura": f"FV-{uid()}",
        "metodo_pago": "efectivo",
        "impuesto_porcentaje": 0,
        "detalles": [{"id_producto": producto_id, "cantidad": 2, "descuento": 0}],
    }
    payload.update(overrides)
    return payload


class TestRegistrarVenta:
    def test_venta_descuenta_stock_y_calcula_total(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"]),
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["estado"] == "pagada"
        assert body["subtotal"] == "3000.00"
        assert body["impuesto"] == "0.00"
        assert body["total"] == "3000.00"
        assert body["cliente_nombre"] == "Cliente Activo"
        assert body["usuario_nombre"]
        assert body["detalles"][0]["precio_unitario"] == "1500.00"
        assert body["detalles"][0]["subtotal"] == "3000.00"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 8

    def test_venta_con_precio_explicito(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 2, "precio_unitario": 1750}],
            ),
        )
        assert response.status_code == 201
        assert response.json()["total"] == "3500.00"
        assert response.json()["detalles"][0]["precio_unitario"] == "1750.00"

    def test_venta_con_descuento(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 2, "descuento": 300}],
            ),
        )
        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == "2700.00"
        assert body["descuento_total"] == "300.00"
        assert body["total"] == "2700.00"

    def test_venta_con_impuesto(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"], impuesto_porcentaje=19),
        )
        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == "3000.00"
        assert body["impuesto"] == "570.00"
        assert body["total"] == "3570.00"

    def test_venta_descuento_e_impuesto(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                impuesto_porcentaje=10,
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 2, "descuento": 500}],
            ),
        )
        assert response.status_code == 201
        body = response.json()
        assert body["subtotal"] == "2500.00"
        assert body["impuesto"] == "250.00"
        assert body["total"] == "2750.00"

    def test_venta_genera_factura_automatica_si_omite(self, api, tokens, producto):
        payload = venta_payload(producto["id_producto"])
        payload.pop("numero_factura")
        response = api.post("/api/v1/ventas/", headers=tokens.vendedor_h, json=payload)
        assert response.status_code == 201
        assert response.json()["numero_factura"].startswith("FV-")
        assert len(response.json()["numero_factura"]) >= 10

    @pytest.mark.parametrize("metodo", ["efectivo", "tarjeta", "transferencia", "pse"])
    def test_metodos_pago(self, api, tokens, producto, metodo):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"], metodo_pago=metodo),
        )
        assert response.status_code == 201
        assert response.json()["metodo_pago"] == metodo

    def test_venta_congela_costo_historico(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        )
        assert response.status_code == 201
        api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"precio_compra": 1},
        )
        with app_context["Session"]() as db:
            detalle = db.query(DetalleVenta).filter_by(id_venta=response.json()["id_venta"]).one()
            assert detalle.costo_unitario == Decimal("1000.00")

    def test_venta_kardex_y_auditoria(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"]),
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            mov = db.query(MovimientoInventario).filter_by(id_venta=response.json()["id_venta"]).one()
            assert mov.tipo_movimiento == "salida_venta"
            assert mov.stock_anterior == 10
            assert mov.stock_nuevo == 8
            assert mov.cantidad == 2
            assert mov.id_usuario == 2
            evento = db.query(Auditoria).filter_by(
                modulo="ventas", registro_id=str(response.json()["id_venta"]), accion="INSERT"
            ).one()
            assert evento is not None
            assert evento.id_usuario == 2

    def test_stock_insuficiente_400_y_rollback(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 11}],
            ),
        )
        assert response.status_code == 400
        assert "Stock insuficiente" in response.json()["detail"]
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_venta_exactamente_stock_disponible(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 10}],
            ),
        )
        assert response.status_code == 201
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 0

    def test_productos_repetidos_400(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[
                    {"id_producto": producto["id_producto"], "cantidad": 1},
                    {"id_producto": producto["id_producto"], "cantidad": 2},
                ],
            ),
        )
        assert response.status_code == 400
        assert "repetidos" in response.json()["detail"]

    def test_factura_duplicada_409(self, api, tokens, producto):
        payload = venta_payload(producto["id_producto"], numero_factura="FV-DUPLICADA")
        assert api.post("/api/v1/ventas/", headers=tokens.vendedor_h, json=payload).status_code == 201
        response = api.post("/api/v1/ventas/", headers=tokens.vendedor_h, json=payload)
        assert response.status_code == 409

    def test_cliente_inexistente_404(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"], id_cliente=99999),
        )
        assert response.status_code == 404

    def test_cliente_inactivo_404(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"], id_cliente=2),
        )
        assert response.status_code == 404

    def test_producto_inexistente_404(self, api, tokens):
        response = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(99999)
        )
        assert response.status_code == 404

    def test_producto_inactivo_400(self, api, tokens, producto):
        api.patch(
            f"/api/v1/productos/{producto['id_producto']}/desactivar", headers=tokens.admin_h
        )
        response = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        )
        assert response.status_code == 400
        assert "inactivo" in response.json()["detail"]

    def test_descuento_mayor_bruto_sin_precio_400(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[{"id_producto": producto["id_producto"], "cantidad": 1, "descuento": 99999}],
            ),
        )
        assert response.status_code == 400
        assert "descuento" in response.json()["detail"].lower()

    def test_descuento_mayor_bruto_con_precio_422(self, api, tokens, producto):
        response = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(
                producto["id_producto"],
                detalles=[{
                    "id_producto": producto["id_producto"],
                    "cantidad": 1,
                    "precio_unitario": 100,
                    "descuento": 101,
                }],
            ),
        )
        assert response.status_code == 422

    @pytest.mark.parametrize(
        "override",
        [
            {"id_cliente": 0},
            {"numero_factura": "F"},
            {"metodo_pago": "bitcoin"},
            {"impuesto_porcentaje": -1},
            {"impuesto_porcentaje": 101},
            {"detalles": []},
            {"detalles": [{"id_producto": 0, "cantidad": 1}]},
            {"detalles": [{"id_producto": 1, "cantidad": 0}]},
            {"detalles": [{"id_producto": 1, "cantidad": 1, "precio_unitario": -1}]},
            {"detalles": [{"id_producto": 1, "cantidad": 1, "descuento": -1}]},
        ],
    )
    def test_payload_invalido_422(self, api, tokens, producto, override):
        payload = venta_payload(producto["id_producto"])
        payload.update(override)
        response = api.post("/api/v1/ventas/", headers=tokens.vendedor_h, json=payload)
        assert response.status_code == 422

    def test_roles_venta(self, api, tokens, producto):
        payload = venta_payload(producto["id_producto"])
        assert api.post("/api/v1/ventas/", headers=tokens.bodeguero_h, json=payload).status_code == 403
        assert api.get("/api/v1/ventas/", headers=tokens.bodeguero_h).status_code == 403
        assert api.post("/api/v1/ventas/", headers=tokens.admin_h, json=payload).status_code == 201


class TestListarObtenerVentas:
    def test_listar_ventas(self, api, tokens, producto):
        api.post("/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"]))
        response = api.get("/api/v1/ventas/", headers=tokens.vendedor_h)
        assert response.status_code == 200
        assert len(response.json()) == 1

    def test_obtener_venta_con_detalles(self, api, tokens, producto):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        response = api.get(f"/api/v1/ventas/{created['id_venta']}", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["detalles"][0]["producto_sku"] == producto["sku"]

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/ventas/99999", headers=tokens.admin_h).status_code == 404

    def test_filtros_ventas(self, api, tokens, producto):
        api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json=venta_payload(producto["id_producto"], id_cliente=1),
        )
        api.post(
            "/api/v1/ventas/",
            headers=tokens.admin_h,
            json=venta_payload(producto["id_producto"], numero_factura=f"FV-{uid()}"),
        )
        cliente = api.get("/api/v1/ventas/?id_cliente=1", headers=tokens.admin_h)
        assert len(cliente.json()) == 2
        usuario = api.get("/api/v1/ventas/?id_usuario=1", headers=tokens.admin_h)
        assert len(usuario.json()) == 1
        estado = api.get("/api/v1/ventas/?estado=pagada", headers=tokens.admin_h)
        assert len(estado.json()) == 2

    def test_filtro_estado_invalido_422(self, api, tokens):
        assert api.get("/api/v1/ventas/?estado=invalido", headers=tokens.admin_h).status_code == 422


class TestAnularVenta:
    def test_anular_reintegra_stock(self, api, tokens, producto):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        response = api.patch(
            f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.admin_h
        )
        assert response.status_code == 200
        assert response.json()["estado"] == "anulada"
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_anular_genera_kardex_devolucion(self, api, tokens, producto, app_context):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        api.patch(f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.admin_h)
        with app_context["Session"]() as db:
            movs = (
                db.query(MovimientoInventario)
                .filter_by(id_venta=created["id_venta"])
                .order_by(MovimientoInventario.id_movimiento)
                .all()
            )
            assert [m.tipo_movimiento for m in movs] == ["salida_venta", "devolucion"]
            assert movs[-1].stock_anterior == 8
            assert movs[-1].stock_nuevo == 10

    def test_anular_dos_veces_400(self, api, tokens, producto):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        assert api.patch(
            f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.admin_h
        ).status_code == 200
        assert api.patch(
            f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.admin_h
        ).status_code == 400

    def test_anular_inexistente_404(self, api, tokens):
        assert api.patch("/api/v1/ventas/99999/anular", headers=tokens.admin_h).status_code == 404

    def test_vendedor_no_puede_anular(self, api, tokens, producto):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        assert api.patch(
            f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.vendedor_h
        ).status_code == 403

    def test_anular_registra_auditoria(self, api, tokens, producto, app_context):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        api.patch(f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.admin_h)
        with app_context["Session"]() as db:
            evento = (
                db.query(Auditoria)
                .filter_by(modulo="ventas", registro_id=str(created["id_venta"]), accion="UPDATE")
                .order_by(Auditoria.id_auditoria.desc())
                .first()
            )
            assert evento is not None
            assert "anulada" in (evento.datos_nuevos or "")

    def test_venta_anulada_no_cuenta_en_reportes(self, api, tokens, producto):
        created = api.post(
            "/api/v1/ventas/", headers=tokens.vendedor_h, json=venta_payload(producto["id_producto"])
        ).json()
        api.patch(f"/api/v1/ventas/{created['id_venta']}/anular", headers=tokens.admin_h)
        dashboard = api.get("/api/v1/reportes/dashboard", headers=tokens.admin_h).json()
        assert dashboard["total_ventas_registradas"] == 0
        assert dashboard["ingresos_totales_ventas"] == 0
        reporte = api.get("/api/v1/reportes/ventas", headers=tokens.admin_h).json()
        assert reporte["cantidad_ventas"] == 0
