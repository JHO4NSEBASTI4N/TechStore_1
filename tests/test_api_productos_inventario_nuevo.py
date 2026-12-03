"""Pruebas de las reglas nuevas solicitadas por el instructor.

Cubren:
- El alta de producto no acepta stock: el inventario solo lo mueve su módulo.
- El precio de venta se calcula con el porcentaje de ganancia (markup).
- Validación en tiempo real del SKU y del nombre comercial.
- Bloqueo de productos repetidos aunque tengan otro código.
"""

from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.precios import calcular_precio_venta
from app.schemas.producto import ProductoCreate


def uid() -> str:
    return uuid4().hex[:8].upper()


def producto_payload(**overrides):
    datos = {
        "id_categoria": 1,
        "id_proveedor": 1,
        "sku": f"NEW-{uid()}",
        "nombre": f"Producto nuevo {uid()}",
        "marca": "Marca Nueva",
        "precio_compra": 1000,
    }
    datos.update(overrides)
    return datos


class TestPrecioAutomatico:
    def test_precio_se_calcula_con_porcentaje_por_defecto(self, api, tokens):
        response = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(precio_compra=1000000),
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["precio_venta"] == "1300000.00"  # 30 % por defecto
        assert float(body["porcentaje_ganancia"]) == pytest.approx(30, abs=0.01)

    @pytest.mark.parametrize(
        "porcentaje,esperado",
        [(20, "1200000.00"), (25, "1250000.00"), (35, "1350000.00"), (40, "1400000.00"), (0, "1000000.00")],
    )
    def test_precio_respeta_el_porcentaje_elegido(self, api, tokens, porcentaje, esperado):
        response = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(precio_compra=1000000, porcentaje_ganancia=porcentaje),
        )
        assert response.status_code == 201, response.text
        assert response.json()["precio_venta"] == esperado

    def test_precio_enviado_tiene_prioridad(self, api, tokens):
        response = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(precio_compra=1000, precio_venta=4321),
        )
        assert response.status_code == 201
        assert response.json()["precio_venta"] == "4321.00"

    def test_precio_menor_al_costo_422(self, api, tokens):
        response = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(precio_compra=1000, precio_venta=999),
        )
        assert response.status_code == 422

    def test_porcentaje_fuera_de_rango_422(self, api, tokens):
        response = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(porcentaje_ganancia=501),
        )
        assert response.status_code == 422


class TestFormulaPrecio:
    @pytest.mark.parametrize(
        "costo,porcentaje,esperado",
        [
            (1000, 30, "1300"),
            (1000, 0, "1000"),
            (999, 33, "1400"),      # redondeo hacia arriba a múltiplos de 100
            (35000, 30, "45500"),
            (1, 30, "100"),
        ],
    )
    def test_calcular_precio_venta(self, costo, porcentaje, esperado):
        assert str(calcular_precio_venta(costo, porcentaje)) == esperado

    def test_porcentaje_negativo_falla(self):
        with pytest.raises(ValueError):
            calcular_precio_venta(1000, -1)

    def test_esquema_calcula_si_no_envian_precio(self):
        p = ProductoCreate(**producto_payload(precio_compra=2000000))
        assert p.precio_venta == Decimal("2600000")


class TestValidacionEnTiempoReal:
    def test_sku_disponible(self, api, tokens):
        sku = f"LIBRE-{uid()}"
        response = api.get(
            f"/api/v1/productos/verificar-sku?sku={sku}", headers=tokens.admin_h
        )
        assert response.status_code == 200
        body = response.json()
        assert body["disponible"] is True
        assert body["sku"] == sku
        assert body["producto_existente"] is None

    def test_sku_existente_lo_informa_con_el_producto(self, api, tokens, producto):
        response = api.get(
            f"/api/v1/productos/verificar-sku?sku={producto['sku'].lower()}",
            headers=tokens.admin_h,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["disponible"] is False
        assert "ya está registrado" in body["mensaje"]
        assert body["producto_existente"]["id_producto"] == producto["id_producto"]

    def test_sku_corto_indica_el_minimo(self, api, tokens):
        body = api.get("/api/v1/productos/verificar-sku?sku=A", headers=tokens.admin_h).json()
        assert body["disponible"] is False
        assert "2 caracteres" in body["mensaje"]

    def test_verificar_sku_en_edicion_excluye_el_mismo_producto(self, api, tokens, producto):
        body = api.get(
            f"/api/v1/productos/verificar-sku?sku={producto['sku']}&excluir_id={producto['id_producto']}",
            headers=tokens.admin_h,
        ).json()
        assert body["disponible"] is True

    def test_nombre_no_registrado(self, api, tokens):
        response = api.get(
            "/api/v1/productos/verificar-nombre",
            headers=tokens.admin_h,
            params={"nombre": "Teclado inalambrico", "marca": "Marca Nueva", "id_categoria": 1, "id_proveedor": 1},
        )
        assert response.status_code == 200
        assert response.json()["disponible"] is True

    def test_nombre_duplicado_lo_informa(self, api, tokens, producto):
        response = api.get(
            "/api/v1/productos/verificar-nombre",
            headers=tokens.admin_h,
            params={
                "nombre": producto["nombre"].upper(),
                "marca": producto["marca"],
                "id_categoria": producto["id_categoria"],
                "id_proveedor": producto["id_proveedor"],
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["disponible"] is False
        assert "Ya existe un producto" in body["mensaje"]
        assert body["producto_existente"]["sku"] == producto["sku"]

    def test_validaciones_requieren_administrador(self, api, tokens):
        assert api.get(
            f"/api/v1/productos/verificar-sku?sku=ABC-1", headers=tokens.vendedor_h
        ).status_code == 403
        assert api.get(
            "/api/v1/productos/verificar-nombre",
            headers=tokens.bodeguero_h,
            params={"nombre": "Equipo", "marca": "Marca"},
        ).status_code == 403


class TestProductoRepetido:
    def test_mismo_nombre_marca_y_categoria_con_otro_sku_409(self, api, tokens):
        primero = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Mouse Gamer RGB 6400 DPI", marca="Logitech"),
        ).json()
        segundo = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="  MOUSE GAMER RGB 6400 dpi  ", marca="LOGITECH"),
        )
        assert segundo.status_code == 409
        detalle = segundo.json()["detail"]
        assert "Ya existe un producto" in detalle
        assert primero["sku"] in detalle

    def test_acentos_y_espacios_no_evitan_el_bloqueo(self, api, tokens):
        api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Monitor 24 pulgadas", marca="Samsung"),
        )
        repetido = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="monitor  24 PULGÁDAS", marca="samsung"),
        )
        assert repetido.status_code == 409

    def test_misma_referencia_en_otra_categoria_se_permite(self, api, tokens):
        datos = producto_payload(nombre="Cable HDMI 2 metros", marca="Genérico")
        assert api.post("/api/v1/productos/", headers=tokens.admin_h, json=datos).status_code == 201
        # Decisión del instructor: nombre + marca + categoría + proveedor.
        otra = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json={**producto_payload(nombre="Cable HDMI 2 metros", marca="Genérico"), "id_categoria": 2, "id_proveedor": 2},
        )
        assert otra.status_code == 201

    def test_misma_marca_distinto_producto_se_permite(self, api, tokens):
        assert api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Teclado mecanico", marca="Redragon"),
        ).status_code == 201
        assert api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Mouse gamer", marca="Redragon"),
        ).status_code == 201

    def test_editar_sin_cambiar_nombre_no_se_bloquea(self, api, tokens):
        creado = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Diadema gamer", marca="HyperX"),
        ).json()
        response = api.put(
            f"/api/v1/productos/{creado['id_producto']}", headers=tokens.admin_h,
            json={"stock_minimo": 9},
        )
        assert response.status_code == 200
        assert response.json()["stock_minimo"] == 9

    def test_editar_producto_para_igualar_a_otro_409(self, api, tokens):
        original = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Webcam Full HD", marca="Logitech"),
        ).json()
        otro = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json=producto_payload(nombre="Webcam HD", marca="Logitech"),
        ).json()
        response = api.put(
            f"/api/v1/productos/{otro['id_producto']}", headers=tokens.admin_h,
            json={"nombre": original["nombre"]},
        )
        assert response.status_code == 409


class TestInventarioUnicaFuente:
    def test_alta_rechaza_stock_actual(self, api, tokens):
        response = api.post(
            "/api/v1/productos/", headers=tokens.admin_h,
            json={**producto_payload(), "stock_actual": 5},
        )
        assert response.status_code == 422
        assert any(e["loc"][-1] == "stock_actual" for e in response.json()["detail"])

    def test_edicion_rechaza_stock_actual(self, api, tokens, producto):
        response = api.put(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h,
            json={"stock_actual": 1},
        )
        assert response.status_code == 422

    def test_ajuste_es_la_via_para_ingresar_existencias(self, api, tokens):
        creado = api.post(
            "/api/v1/productos/", headers=tokens.admin_h, json=producto_payload()
        ).json()
        assert creado["stock_actual"] == 0
        ajuste = api.post(
            "/api/v1/inventario/ajustes", headers=tokens.admin_h,
            json={
                "id_producto": creado["id_producto"],
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 25,
                "motivo": "Ingreso inicial de mercancía",
            },
        )
        assert ajuste.status_code == 201
        assert api.get(
            f"/api/v1/productos/{creado['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 25


class TestHistorialInventario:
    def test_movimientos_traen_texto_comprensible(self, api, tokens, producto):
        api.post(
            "/api/v1/inventario/ajustes", headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_positivo",
                "cantidad": 4,
                "motivo": "Reposición de vitrina",
            },
        )
        mov = api.get(
            f"/api/v1/inventario/movimientos?id_producto={producto['id_producto']}",
            headers=tokens.admin_h,
        ).json()[0]
        assert mov["tipo_legible"] == "Entrada manual"
        assert mov["direccion_stock"] == "entrada"
        assert mov["diferencia"] == 4
        assert mov["usuario_nombre"]

    def test_resumen_del_historial(self, api, tokens, producto):
        api.post(
            "/api/v1/inventario/ajustes", headers=tokens.admin_h,
            json={
                "id_producto": producto["id_producto"],
                "tipo_movimiento": "ajuste_negativo",
                "cantidad": 2,
                "motivo": "Producto dañado",
            },
        )
        resumen = api.get("/api/v1/inventario/resumen", headers=tokens.admin_h).json()
        assert resumen["total_movimientos"] >= 2
        assert resumen["entradas"] >= 1
        assert resumen["salidas"] >= 1
        assert resumen["unidades_ingresadas"] >= 10
        assert resumen["unidades_egresadas"] >= 2
        assert resumen["productos_con_movimiento"] >= 1
        assert resumen["ultimo_movimiento"]

    def test_resumen_solo_admin_y_bodeguero(self, api, tokens):
        assert api.get("/api/v1/inventario/resumen", headers=tokens.admin_h).status_code == 200
        assert api.get("/api/v1/inventario/resumen", headers=tokens.bodeguero_h).status_code == 200
        assert api.get("/api/v1/inventario/resumen", headers=tokens.vendedor_h).status_code == 403

    def test_configuracion_precios(self, api, tokens):
        body = api.get("/api/v1/productos/configuracion-precios", headers=tokens.admin_h).json()
        assert body["margen_ganancia_defecto"] == pytest.approx(30)
        assert 30 in body["porcentajes_sugeridos"]
        assert "precio_compra" in body["formula"]
