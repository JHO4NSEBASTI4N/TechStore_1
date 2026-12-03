"""Pruebas de inventario/kardex, ajustes, alertas y auditoría."""

from __future__ import annotations

import pytest

from app.models.auditoria import Auditoria
from app.models.movimiento_inventario import MovimientoInventario
from app.models.producto import Producto


class TestMovimientosInventario:
    def test_listar_vacio(self, api, tokens):
        response = api.get("/api/v1/inventario/movimientos", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json() == []

    def test_stock_inicial_aparece_en_kardex(self, api, tokens, producto):
        response = api.get("/api/v1/inventario/movimientos", headers=tokens.admin_h)
        assert response.status_code == 200
        movs = response.json()
        assert len(movs) == 1
        mov = movs[0]
        assert mov["id_producto"] == producto["id_producto"]
        assert mov["producto_sku"] == producto["sku"]
        assert mov["producto_nombre"] == producto["nombre"]
        assert mov["usuario_nombre"]
        assert mov["tipo_movimiento"] == "ajuste_positivo"
        assert mov["cantidad"] == 10
        assert mov["stock_anterior"] == 0
        assert mov["stock_nuevo"] == 10
        assert mov["compra_factura"] is None
        assert mov["venta_factura"] is None

    def test_filtro_por_producto(self, api, tokens, producto):
        otro = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": "OTRO-MOV",
                "nombre": "Otro producto",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        ).json()
        response = api.get(
            f"/api/v1/inventario/movimientos?id_producto={producto['id_producto']}",
            headers=tokens.admin_h,
        )
        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["id_producto"] == producto["id_producto"]
        assert all(m["id_producto"] == producto["id_producto"] for m in response.json())
        assert otro["id_producto"] != producto["id_producto"]

    def test_filtro_tipo_movimiento(self, api, tokens, producto):
        response = api.get(
            "/api/v1/inventario/movimientos?tipo_movimiento=ajuste_positivo",
            headers=tokens.admin_h,
        )
        assert response.status_code == 200
        assert len(response.json()) == 1
        response = api.get(
            "/api/v1/inventario/movimientos?tipo_movimiento=salida_venta",
            headers=tokens.admin_h,
        )
        assert response.status_code == 200
        assert response.json() == []

    def test_filtro_tipo_invalido_422(self, api, tokens):
        assert api.get(
            "/api/v1/inventario/movimientos?tipo_movimiento=robo",
            headers=tokens.admin_h,
        ).status_code == 422

    def test_limite_y_orden(self, api, tokens, producto):
        for i in range(3):
            api.post(
                "/api/v1/inventario/ajustes",
                headers=tokens.admin_h,
                json={
                    "id_producto": producto["id_producto"],
                    "tipo_movimiento": "ajuste_positivo",
                    "cantidad": 1,
                    "motivo": f"Ajuste {i}",
                },
            )
        response = api.get(
            "/api/v1/inventario/movimientos?limite=2", headers=tokens.admin_h
        )
        assert response.status_code == 200
        assert len(response.json()) == 2
        ids = [m["id_movimiento"] for m in response.json()]
        assert ids == sorted(ids, reverse=True)

    @pytest.mark.parametrize("limite", [0, -1, 1001])
    def test_limite_invalido_422(self, api, tokens, limite):
        assert api.get(
            f"/api/v1/inventario/movimientos?limite={limite}", headers=tokens.admin_h
        ).status_code == 422

    def test_roles_movimientos(self, api, tokens):
        assert api.get("/api/v1/inventario/movimientos", headers=tokens.bodeguero_h).status_code == 200
        assert api.get("/api/v1/inventario/movimientos", headers=tokens.vendedor_h).status_code == 403

    def test_compra_y_venta_se_ven_en_kardex(self, api, tokens, producto):
        compra = api.post(
            "/api/v1/compras/",
            headers=tokens.admin_h,
            json={
                "id_proveedor": 1,
                "numero_factura": "FC-KARDEX",
                "detalles": [{"id_producto": producto["id_producto"], "cantidad": 5, "precio_unitario": 900}],
            },
        ).json()
        venta = api.post(
            "/api/v1/ventas/",
            headers=tokens.vendedor_h,
            json={
                "id_cliente": 1,
                "numero_factura": "FV-KARDEX",
                "detalles": [{"id_producto": producto["id_producto"], "cantidad": 2}],
            },
        ).json()
        response = api.get(
            f"/api/v1/inventario/movimientos?id_producto={producto['id_producto']}",
            headers=tokens.admin_h,
        )
        assert response.status_code == 200
        movs = response.json()
        assert any(m["tipo_movimiento"] == "entrada_compra" and m["compra_factura"] == "FC-KARDEX" for m in movs)
        assert any(m["tipo_movimiento"] == "salida_venta" and m["venta_factura"] == "FV-KARDEX" for m in movs)
        assert compra["id_compra"] > 0 and venta["id_venta"] > 0


class TestAlertasStock:
    def test_alertas_todos_los_roles(self, api, tokens):
        for token in (tokens.admin, tokens.vendedor, tokens.bodeguero):
            response = api.get(
                "/api/v1/inventario/alertas-stock",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200

    def test_producto_con_stock_menor_o_igual_minimo(self, api, tokens):
        # El producto nace con stock 0; con stock_minimo 5 queda en alerta.
        api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": "BAJO-STOCK",
                "nombre": "Producto bajo stock",
                "marca": "Marca",
                "precio_compra": 10,
                "precio_venta": 20,
                "stock_minimo": 5,
            },
        )
        response = api.get("/api/v1/inventario/alertas-stock", headers=tokens.admin_h)
        assert response.status_code == 200
        assert any(p["sku"] == "BAJO-STOCK" for p in response.json())

    def test_no_alerta_si_stock_supera_minimo(self, api, tokens, producto):
        response = api.get("/api/v1/inventario/alertas-stock", headers=tokens.admin_h)
        assert response.status_code == 200
        assert not any(p["id_producto"] == producto["id_producto"] for p in response.json())

    def test_no_alerta_producto_inactivo(self, api, tokens):
        created = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": "INACTIVO-BAJO",
                "nombre": "Inactivo bajo stock",
                "marca": "Marca",
                "precio_compra": 10,
                "precio_venta": 20,
                "stock_minimo": 5,
                "estado": "inactivo",
            },
        ).json()
        response = api.get("/api/v1/inventario/alertas-stock", headers=tokens.admin_h)
        assert response.status_code == 200
        assert not any(p["id_producto"] == created["id_producto"] for p in response.json())


class TestAjustesInventario:
    def test_ajuste_positivo(self, api, tokens, producto):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 5,
                "motivo": "Ingreso por conteo físico",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["tipo_movimiento"] == "ajuste_positivo"
        assert body["stock_anterior"] == 10
        assert body["stock_nuevo"] == 15
        assert body["cantidad"] == 5
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 15

    def test_ajuste_negativo(self, api, tokens, producto):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.bodeguero_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_negativo",
                "cantidad": 4,
                "motivo": "Salida por avería",
            },
        )
        assert response.status_code == 201
        assert response.json()["stock_anterior"] == 10
        assert response.json()["stock_nuevo"] == 6

    def test_ajuste_negativo_igual_stock(self, api, tokens, producto):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_negativo",
                "cantidad": 10,
                "motivo": "Salida total de inventario",
            },
        )
        assert response.status_code == 201
        assert response.json()["stock_nuevo"] == 0

    def test_ajuste_negativo_supera_stock_400_y_rollback(self, api, tokens, producto):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_negativo",
                "cantidad": 11,
                "motivo": "Salida imposible",
            },
        )
        assert response.status_code == 400
        assert "stock" in response.json()["detail"].lower()
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_devolucion_suma_stock(self, api, tokens, producto):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "devolucion",
                "cantidad": 2,
                "motivo": "Devolución de cliente",
            },
        )
        assert response.status_code == 201
        assert response.json()["stock_nuevo"] == 12
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 12

    def test_ajuste_producto_inexistente_404(self, api, tokens):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.admin_h,
            json={
                "id_producto": 99999,
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 1,
                "motivo": "Producto inexistente",
            },
        )
        assert response.status_code == 404

    @pytest.mark.parametrize(
        "payload",
        [
            {"id_producto": 1, "tipo_movimiento": "entrada", "cantidad": 1, "motivo": "Prueba"},
            {"id_producto": 1, "tipo_movimiento": "ajuste_positivo", "cantidad": 0, "motivo": "Prueba"},
            {"id_producto": 1, "tipo_movimiento": "ajuste_positivo", "cantidad": -1, "motivo": "Prueba"},
            {"id_producto": 1, "tipo_movimiento": "ajuste_positivo", "cantidad": 1, "motivo": "ab"},
        ],
    )
    def test_ajuste_payload_invalido_422(self, api, tokens, payload):
        assert api.post(
            "/api/v1/inventario/ajustes", headers=tokens.admin_h, json=payload
        ).status_code == 422

    def test_vendedor_no_ajusta(self, api, tokens, producto):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.vendedor_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 1,
                "motivo": "No permitido",
            },
        )
        assert response.status_code == 403

    def test_ajuste_registra_kardex_y_auditoria(self, api, tokens, producto, app_context):
        response = api.post(
            "/api/v1/inventario/ajustes",
            headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 3,
                "motivo": "Ajuste auditable",
            },
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            mov = db.query(MovimientoInventario).filter_by(
                id_movimiento=response.json()["id_movimiento"]
            ).one()
            assert mov.motivo == "Ajuste auditable"
            assert mov.id_usuario == 1
            evento = db.query(Auditoria).filter_by(
                modulo="inventario",
                tabla_afectada="movimientos_inventario",
                registro_id=str(mov.id_movimiento),
                accion="INSERT",
            ).one()
            assert evento is not None
            assert "Ajuste auditable" in (evento.datos_nuevos or "")


class TestAuditoria:
    def test_listar_requiere_admin(self, api, tokens):
        assert api.get("/api/v1/auditoria/", headers=tokens.admin_h).status_code == 200
        assert api.get("/api/v1/auditoria/", headers=tokens.vendedor_h).status_code == 403
        assert api.get("/api/v1/auditoria/", headers=tokens.bodeguero_h).status_code == 403

    def test_login_deja_eventos_de_los_tres_roles(self, api):
        for email, password in (
            ("admin@techstore.com", "Admin123*"),
            ("vendedor@techstore.com", "Vendedor123*"),
            ("bodega@techstore.com", "Bodega123*"),
        ):
            assert api.post(
                "/api/v1/auth/login", json={"email": email, "password": password}
            ).status_code == 200
        admin_token = api.post(
            "/api/v1/auth/login",
            json={"email": "admin@techstore.com", "password": "Admin123*"},
        ).json()["access_token"]
        response = api.get(
            "/api/v1/auditoria/?modulo=autenticacion&accion=LOGIN",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code == 200
        assert len(response.json()) == 4
        assert all(e["modulo"] == "autenticacion" for e in response.json())
        assert all(e["accion"] == "LOGIN" for e in response.json())
        assert all(e["usuario_nombre"] for e in response.json())

    def test_filtros_auditoria(self, api, tokens):
        api.post(
            "/api/v1/categorias/",
            headers=tokens.admin_h,
            json={"nombre": "Categoria auditoria"},
        )
        api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": "AUD-FILTRO",
                "nombre": "Producto auditoria",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        )
        por_modulo = api.get("/api/v1/auditoria/?modulo=productos", headers=tokens.admin_h)
        assert por_modulo.status_code == 200
        assert len(por_modulo.json()) == 1
        assert por_modulo.json()[0]["tabla_afectada"] == "productos"
        por_tabla = api.get(
            "/api/v1/auditoria/?tabla_afectada=categorias", headers=tokens.admin_h
        )
        assert len(por_tabla.json()) == 1
        por_accion = api.get("/api/v1/auditoria/?accion=INSERT", headers=tokens.admin_h)
        assert len(por_accion.json()) == 2
        por_usuario = api.get("/api/v1/auditoria/?id_usuario=1", headers=tokens.admin_h)
        assert len(por_usuario.json()) == 2
        limitado = api.get("/api/v1/auditoria/?limite=1", headers=tokens.admin_h)
        assert len(limitado.json()) == 1

    @pytest.mark.parametrize(
        "query",
        [
            "accion=BORRAR",
            "id_usuario=0",
            "limite=0",
            "limite=1001",
            "fecha_desde=no-fecha",
        ],
    )
    def test_filtros_invalidos_422(self, api, tokens, query):
        assert api.get(f"/api/v1/auditoria/?{query}", headers=tokens.admin_h).status_code == 422

    def test_evento_contiene_datos_json_e_ip(self, api, tokens, app_context):
        api.post(
            "/api/v1/categorias/",
            headers={**tokens.admin_h, "X-Forwarded-For": "198.51.100.20"},
            json={"nombre": "Categoria con IP"},
        )
        with app_context["Session"]() as db:
            evento = (
                db.query(Auditoria)
                .filter_by(modulo="categorias", accion="INSERT")
                .order_by(Auditoria.id_auditoria.desc())
                .first()
            )
            assert evento.direccion_ip == "198.51.100.20"
            assert "Categoria con IP" in evento.datos_nuevos
            assert evento.datos_anteriores is None
