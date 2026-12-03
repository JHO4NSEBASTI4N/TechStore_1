"""Pruebas de dashboard, reportes JSON y exportaciones Excel/PDF."""

from __future__ import annotations

from io import BytesIO

import pytest
from openpyxl import load_workbook


def _seed_operacion(api, tokens, producto):
    """Compra 10 a 1000 y vende 2 a 1500."""
    compra = api.post(
        "/api/v1/compras/",
        headers=tokens.admin_h,
        json={
            "id_proveedor": 1,
            "numero_factura": "FC-REPORTE",
            "detalles": [
                {"id_producto": producto["id_producto"], "cantidad": 10, "precio_unitario": 1000}
            ],
        },
    ).json()
    venta = api.post(
        "/api/v1/ventas/",
        headers=tokens.vendedor_h,
        json={
            "id_cliente": 1,
            "numero_factura": "FV-REPORTE",
            "detalles": [{"id_producto": producto["id_producto"], "cantidad": 2}],
        },
    ).json()
    return compra, venta


class TestDashboard:
    def test_dashboard_vacio(self, api, tokens):
        response = api.get("/api/v1/reportes/dashboard", headers=tokens.admin_h)
        assert response.status_code == 200
        body = response.json()
        for key in (
            "categorias_activas",
            "productos_activos",
            "productos_bajo_stock",
            "unidades_en_inventario",
            "proveedores_activos",
            "clientes_activos",
            "total_compras_registradas",
            "valor_total_compras",
            "total_ventas_registradas",
            "ingresos_totales_ventas",
            "costo_productos_vendidos",
            "utilidad_bruta",
        ):
            assert key in body
        assert body["categorias_activas"] == 2
        assert body["proveedores_activos"] == 2
        assert body["clientes_activos"] == 1
        assert body["total_compras_registradas"] == 0
        assert body["total_ventas_registradas"] == 0

    def test_dashboard_con_operacion(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        body = api.get("/api/v1/reportes/dashboard", headers=tokens.admin_h).json()
        assert body["total_compras_registradas"] == 1
        assert body["valor_total_compras"] == 10000
        assert body["total_ventas_registradas"] == 1
        assert body["ingresos_totales_ventas"] == 3000
        assert body["costo_productos_vendidos"] == 2000
        assert body["utilidad_bruta"] == 1000
        assert body["productos_activos"] == 1
        assert body["unidades_en_inventario"] == 18
        assert body["productos_bajo_stock"] == 0

    def test_dashboard_roles(self, api, tokens):
        for token in (tokens.admin, tokens.vendedor, tokens.bodeguero):
            response = api.get(
                "/api/v1/reportes/dashboard",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200


class TestReporteCompras:
    def test_reporte_vacio(self, api, tokens):
        response = api.get("/api/v1/reportes/compras", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json() == {
            "cantidad_compras": 0,
            "valor_total_compras": 0,
            "compras": [],
        }

    def test_reporte_compras(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        response = api.get("/api/v1/reportes/compras", headers=tokens.bodeguero_h)
        assert response.status_code == 200
        body = response.json()
        assert body["cantidad_compras"] == 1
        assert body["valor_total_compras"] == 10000
        assert body["compras"][0]["numero_factura"] == "FC-REPORTE"
        assert body["compras"][0]["proveedor"] == "Proveedor Uno"
        assert body["compras"][0]["total"] == 10000
        assert body["compras"][0]["estado"] == "recibida"

    def test_filtro_proveedor(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        response = api.get("/api/v1/reportes/compras?id_proveedor=2", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["cantidad_compras"] == 0
        response = api.get("/api/v1/reportes/compras?id_proveedor=1", headers=tokens.admin_h)
        assert response.json()["cantidad_compras"] == 1

    def test_filtro_proveedor_invalido_422(self, api, tokens):
        assert api.get("/api/v1/reportes/compras?id_proveedor=0", headers=tokens.admin_h).status_code == 422

    def test_anulada_no_cuenta(self, api, tokens, producto):
        compra, _ = _seed_operacion(api, tokens, producto)
        api.patch(f"/api/v1/compras/{compra['id_compra']}/anular", headers=tokens.admin_h)
        body = api.get("/api/v1/reportes/compras", headers=tokens.admin_h).json()
        assert body["cantidad_compras"] == 0
        assert body["valor_total_compras"] == 0


class TestReporteVenta:
    def test_reporte_vacio(self, api, tokens):
        response = api.get("/api/v1/reportes/ventas", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json() == {
            "cantidad_ventas": 0,
            "ingresos_totales": 0,
            "descuentos_totales": 0,
            "ventas": [],
        }

    def test_reporte_ventas(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        response = api.get("/api/v1/reportes/ventas", headers=tokens.vendedor_h)
        assert response.status_code == 200
        body = response.json()
        assert body["cantidad_ventas"] == 1
        assert body["ingresos_totales"] == 3000
        assert body["descuentos_totales"] == 0
        venta = body["ventas"][0]
        assert venta["numero_factura"] == "FV-REPORTE"
        assert venta["cliente"] == "Cliente Activo"
        assert venta["metodo_pago"] == "efectivo"
        assert venta["total"] == 3000

    def test_filtro_cliente(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        assert api.get("/api/v1/reportes/ventas?id_cliente=2", headers=tokens.admin_h).json()["cantidad_ventas"] == 0
        assert api.get("/api/v1/reportes/ventas?id_cliente=1", headers=tokens.admin_h).json()["cantidad_ventas"] == 1

    def test_filtro_cliente_invalido_422(self, api, tokens):
        assert api.get("/api/v1/reportes/ventas?id_cliente=0", headers=tokens.admin_h).status_code == 422

    def test_anulada_no_cuenta(self, api, tokens, producto):
        _, venta = _seed_operacion(api, tokens, producto)
        api.patch(f"/api/v1/ventas/{venta['id_venta']}/anular", headers=tokens.admin_h)
        body = api.get("/api/v1/reportes/ventas", headers=tokens.admin_h).json()
        assert body["cantidad_ventas"] == 0
        assert body["ingresos_totales"] == 0


class TestProductosMasVendidos:
    def test_ranking_vacio(self, api, tokens):
        response = api.get("/api/v1/reportes/productos-mas-vendidos", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json() == []

    def test_ranking(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        response = api.get("/api/v1/reportes/productos-mas-vendidos", headers=tokens.vendedor_h)
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        row = body[0]
        assert row["id_producto"] == producto["id_producto"]
        assert row["unidades_vendidas"] == 2
        assert row["ingresos_generados"] == 3000
        assert row["costo_productos_vendidos"] == 2000
        assert row["utilidad_bruta"] == 1000
        assert row["stock_actual"] == 18

    @pytest.mark.parametrize("limite", [0, -1, 51])
    def test_limite_invalido(self, api, tokens, limite):
        assert api.get(
            f"/api/v1/reportes/productos-mas-vendidos?limite={limite}", headers=tokens.admin_h
        ).status_code == 422

    def test_limite_valido(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        assert api.get(
            "/api/v1/reportes/productos-mas-vendidos?limite=1", headers=tokens.admin_h
        ).status_code == 200

    def test_anulada_no_aparece(self, api, tokens, producto):
        _, venta = _seed_operacion(api, tokens, producto)
        api.patch(f"/api/v1/ventas/{venta['id_venta']}/anular", headers=tokens.admin_h)
        assert api.get(
            "/api/v1/reportes/productos-mas-vendidos", headers=tokens.admin_h
        ).json() == []


class TestResumenFinanciero:
    def test_vacio(self, api, tokens):
        response = api.get("/api/v1/reportes/resumen-financiero", headers=tokens.admin_h)
        assert response.status_code == 200
        body = response.json()
        assert body["valor_total_compras"] == 0
        assert body["ingresos_por_ventas"] == 0
        assert body["costo_productos_vendidos"] == 0
        assert body["utilidad_bruta"] == 0
        assert body["existencias_finales"] == []

    def test_resumen(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        response = api.get("/api/v1/reportes/resumen-financiero", headers=tokens.admin_h)
        assert response.status_code == 200
        body = response.json()
        assert body["valor_total_compras"] == 10000
        assert body["ingresos_por_ventas"] == 3000
        assert body["costo_productos_vendidos"] == 2000
        assert body["utilidad_bruta"] == 1000
        assert body["valor_inventario_actual_al_costo"] == 18000
        existencia = body["existencias_finales"][0]
        assert existencia["id_producto"] == producto["id_producto"]
        assert existencia["stock_actual"] == 18
        assert existencia["costo_unitario"] == 1000
        assert existencia["valor_inventario_costo"] == 18000

    def test_resumen_usa_costo_historico_no_costo_actual(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"precio_compra": 1},
        )
        body = api.get("/api/v1/reportes/resumen-financiero", headers=tokens.admin_h).json()
        assert body["costo_productos_vendidos"] == 2000
        assert body["utilidad_bruta"] == 1000

    def test_solo_admin(self, api, tokens):
        assert api.get("/api/v1/reportes/resumen-financiero", headers=tokens.vendedor_h).status_code == 403
        assert api.get("/api/v1/reportes/resumen-financiero", headers=tokens.bodeguero_h).status_code == 403


class TestExportaciones:
    @pytest.mark.parametrize(
        "tipo,roles",
        [
            ("ventas", ("admin", "vendedor")),
            ("compras", ("admin", "bodeguero")),
            ("top", ("admin", "vendedor")),
            ("finanzas", ("admin",)),
        ],
    )
    def test_excel_por_rol(self, api, tokens, producto, tipo, roles):
        _seed_operacion(api, tokens, producto)
        for rol in ("admin", "vendedor", "bodeguero"):
            token = getattr(tokens, rol)
            response = api.get(
                f"/api/v1/reportes/exportar/excel?tipo={tipo}",
                headers={"Authorization": f"Bearer {token}"},
            )
            if rol in roles:
                assert response.status_code == 200, (tipo, rol, response.text[:500])
                assert response.headers["content-type"].startswith(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )
                assert "attachment" in response.headers["content-disposition"]
                assert ".xlsx" in response.headers["content-disposition"]
                assert response.content[:2] == b"PK"
                wb = load_workbook(BytesIO(response.content), data_only=False)
                assert wb.sheetnames
            else:
                assert response.status_code == 403

    @pytest.mark.parametrize(
        "tipo,roles",
        [
            ("ventas", ("admin", "vendedor")),
            ("compras", ("admin", "bodeguero")),
            ("top", ("admin", "vendedor")),
            ("finanzas", ("admin",)),
        ],
    )
    def test_pdf_por_rol(self, api, tokens, producto, tipo, roles):
        _seed_operacion(api, tokens, producto)
        for rol in ("admin", "vendedor", "bodeguero"):
            token = getattr(tokens, rol)
            response = api.get(
                f"/api/v1/reportes/exportar/pdf?tipo={tipo}",
                headers={"Authorization": f"Bearer {token}"},
            )
            if rol in roles:
                assert response.status_code == 200, (tipo, rol, response.text[:500])
                assert response.headers["content-type"] == "application/pdf"
                assert "attachment" in response.headers["content-disposition"]
                assert ".pdf" in response.headers["content-disposition"]
                assert response.content.startswith(b"%PDF")
                assert len(response.content) > 1000
            else:
                assert response.status_code == 403

    def test_exportacion_tipo_invalido_422(self, api, tokens):
        assert api.get(
            "/api/v1/reportes/exportar/excel?tipo=otro", headers=tokens.admin_h
        ).status_code == 422
        assert api.get(
            "/api/v1/reportes/exportar/pdf?tipo=otro", headers=tokens.admin_h
        ).status_code == 422

    def test_exportacion_requiere_token(self, api):
        assert api.get("/api/v1/reportes/exportar/excel").status_code == 401
        assert api.get("/api/v1/reportes/exportar/pdf").status_code == 401

    def test_exportacion_con_filtros_fecha(self, api, tokens, producto):
        _seed_operacion(api, tokens, producto)
        response = api.get(
            "/api/v1/reportes/exportar/excel?tipo=ventas"
            "&fecha_desde=2020-01-01T00:00:00&fecha_hasta=2030-01-01T00:00:00",
            headers=tokens.admin_h,
        )
        assert response.status_code == 200
        assert response.content[:2] == b"PK"
