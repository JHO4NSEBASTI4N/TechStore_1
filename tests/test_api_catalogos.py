"""Pruebas CRUD de usuarios, categorías, proveedores, clientes y productos."""

from __future__ import annotations

import uuid

import pytest

from app.models.auditoria import Auditoria
from app.models.categoria import Categoria
from app.models.cliente import Cliente
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.usuario import Usuario


def uid() -> str:
    return uuid.uuid4().hex[:8].upper()


class TestCategorias:
    def test_listar_semilla(self, api, tokens):
        response = api.get("/api/v1/categorias/", headers=tokens.admin_h)
        assert response.status_code == 200
        names = {c["nombre"] for c in response.json()}
        assert {"Perifericos", "Portatiles", "Inactiva"} <= names

    def test_filtrar_estado_activa(self, api, tokens):
        response = api.get("/api/v1/categorias/?estado=activa", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()
        assert all(c["estado"] == "activa" for c in response.json())

    def test_filtrar_estado_invalido_422(self, api, tokens):
        assert api.get("/api/v1/categorias/?estado=borrada", headers=tokens.admin_h).status_code == 422

    def test_obtener_por_id(self, api, tokens):
        response = api.get("/api/v1/categorias/1", headers=tokens.vendedor_h)
        assert response.status_code == 200
        assert response.json()["id_categoria"] == 1
        assert response.json()["nombre"] == "Perifericos"

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/categorias/99999", headers=tokens.admin_h).status_code == 404

    def test_crear_categoria(self, api, tokens):
        response = api.post(
            "/api/v1/categorias/",
            headers=tokens.admin_h,
            json={"nombre": f"  Categoría {uid()}  ", "descripcion": "  Nueva  "},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["id_categoria"] > 0
        assert body["descripcion"] == "Nueva"
        assert body["estado"] == "activa"
        assert body["nombre"] == body["nombre"].strip()

    def test_crear_nombre_duplicado_409(self, api, tokens):
        response = api.post(
            "/api/v1/categorias/",
            headers=tokens.admin_h,
            json={"nombre": "Perifericos"},
        )
        assert response.status_code == 409
        assert "Ya existe" in response.json()["detail"]

    @pytest.mark.parametrize("nombre", ["A", "", "X" * 81])
    def test_crear_nombre_invalido_422(self, api, tokens, nombre):
        response = api.post(
            "/api/v1/categorias/", headers=tokens.admin_h, json={"nombre": nombre}
        )
        assert response.status_code == 422

    def test_actualizar_categoria(self, api, tokens):
        response = api.put(
            "/api/v1/categorias/1",
            headers=tokens.admin_h,
            json={"nombre": "Periféricos actualizados", "descripcion": "Editada"},
        )
        assert response.status_code == 200
        assert response.json()["nombre"] == "Periféricos actualizados"
        assert response.json()["descripcion"] == "Editada"

    def test_actualizar_nombre_duplicado_409(self, api, tokens):
        response = api.put(
            "/api/v1/categorias/1",
            headers=tokens.admin_h,
            json={"nombre": "Portatiles"},
        )
        assert response.status_code == 409

    def test_actualizar_inexistente_404(self, api, tokens):
        response = api.put(
            "/api/v1/categorias/99999",
            headers=tokens.admin_h,
            json={"nombre": "No existe"},
        )
        assert response.status_code == 404

    def test_desactivar_categoria(self, api, tokens):
        response = api.patch("/api/v1/categorias/1/desactivar", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["estado"] == "inactiva"

    def test_eliminar_categoria_sin_productos_204(self, api, tokens):
        created = api.post(
            "/api/v1/categorias/",
            headers=tokens.admin_h,
            json={"nombre": f"Temporal {uid()}"},
        ).json()
        response = api.delete(
            f"/api/v1/categorias/{created['id_categoria']}", headers=tokens.admin_h
        )
        assert response.status_code == 204
        assert api.get(
            f"/api/v1/categorias/{created['id_categoria']}", headers=tokens.admin_h
        ).status_code == 404

    def test_eliminar_categoria_con_productos_409(self, api, tokens, producto):
        response = api.delete("/api/v1/categorias/1", headers=tokens.admin_h)
        assert response.status_code == 409
        assert "productos asociados" in response.json()["detail"]

    def test_auditoria_categoria(self, api, tokens, app_context):
        created = api.post(
            "/api/v1/categorias/",
            headers=tokens.admin_h,
            json={"nombre": f"Auditable {uid()}"},
        ).json()
        with app_context["Session"]() as db:
            evento = (
                db.query(Auditoria)
                .filter_by(modulo="categorias", registro_id=str(created["id_categoria"]), accion="INSERT")
                .first()
            )
            assert evento is not None
            assert evento.id_usuario == 1

    def test_roles_lectura_escritura(self, api, tokens):
        assert api.get("/api/v1/categorias/", headers=tokens.vendedor_h).status_code == 200
        assert api.get("/api/v1/categorias/", headers=tokens.bodeguero_h).status_code == 200
        for token in (tokens.vendedor, tokens.bodeguero):
            response = api.post(
                "/api/v1/categorias/",
                headers={"Authorization": f"Bearer {token}"},
                json={"nombre": f"No permitida {uid()}"},
            )
            assert response.status_code == 403


class TestProveedores:
    def test_listar_y_buscar(self, api, tokens):
        response = api.get("/api/v1/proveedores/?buscar=Proveedor%20Uno", headers=tokens.admin_h)
        assert response.status_code == 200
        assert len(response.json()) == 1
        assert response.json()[0]["razon_social"] == "Proveedor Uno"

    def test_filtrar_estado(self, api, tokens):
        response = api.get("/api/v1/proveedores/?estado=inactivo", headers=tokens.admin_h)
        assert response.status_code == 200
        assert all(p["estado"] == "inactivo" for p in response.json())

    def test_obtener_por_id(self, api, tokens):
        response = api.get("/api/v1/proveedores/1", headers=tokens.bodeguero_h)
        assert response.status_code == 200
        assert response.json()["nit"] == "900000001-1"

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/proveedores/99999", headers=tokens.admin_h).status_code == 404

    def test_crear_proveedor_y_normaliza(self, api, tokens):
        response = api.post(
            "/api/v1/proveedores/",
            headers=tokens.admin_h,
            json={
                "nit": f"NIT-{uid()}",
                "razon_social": "  Proveedor Nuevo  ",
                "email": "NUEVO@TEST.COM",
                "ciudad": "  Cali  ",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["razon_social"] == "Proveedor Nuevo"
        assert body["email"] == "nuevo@test.com"
        assert body["ciudad"] == "Cali"

    def test_crear_nit_duplicado_409(self, api, tokens):
        response = api.post(
            "/api/v1/proveedores/",
            headers=tokens.admin_h,
            json={"nit": "900000001-1", "razon_social": "Otro"},
        )
        assert response.status_code == 409
        assert "NIT" in response.json()["detail"]

    def test_crear_email_duplicado_409(self, api, tokens):
        response = api.post(
            "/api/v1/proveedores/",
            headers=tokens.admin_h,
            json={"nit": f"NIT-{uid()}", "razon_social": "Otro", "email": "PROVEEDOR1@TEST.COM"},
        )
        assert response.status_code == 409
        assert "correo" in response.json()["detail"].lower()

    @pytest.mark.parametrize(
        "payload",
        [
            {"nit": "123", "razon_social": "Proveedor"},
            {"nit": "1234", "razon_social": "X"},
            {"nit": "1234", "razon_social": "Proveedor", "email": "no-email"},
            {"nit": "1234", "razon_social": "Proveedor", "estado": "eliminado"},
        ],
    )
    def test_crear_invalido_422(self, api, tokens, payload):
        assert api.post("/api/v1/proveedores/", headers=tokens.admin_h, json=payload).status_code == 422

    def test_actualizar_proveedor(self, api, tokens):
        response = api.put(
            "/api/v1/proveedores/1",
            headers=tokens.admin_h,
            json={"razon_social": "Proveedor Uno Editado", "telefono": " 3001234567 "},
        )
        assert response.status_code == 200
        assert response.json()["razon_social"] == "Proveedor Uno Editado"
        assert response.json()["telefono"] == "3001234567"

    def test_actualizar_nit_duplicado_409(self, api, tokens):
        response = api.put(
            "/api/v1/proveedores/1",
            headers=tokens.admin_h,
            json={"nit": "900000002-2"},
        )
        assert response.status_code == 409

    def test_desactivar_proveedor(self, api, tokens):
        response = api.patch("/api/v1/proveedores/1/desactivar", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["estado"] == "inactivo"

    def test_roles_proveedores(self, api, tokens):
        assert api.get("/api/v1/proveedores/", headers=tokens.bodeguero_h).status_code == 200
        assert api.get("/api/v1/proveedores/", headers=tokens.vendedor_h).status_code == 403
        assert api.post(
            "/api/v1/proveedores/",
            headers=tokens.bodeguero_h,
            json={"nit": f"N{uid()}", "razon_social": "No permitido"},
        ).status_code == 403

    def test_auditoria_proveedor(self, api, tokens, app_context):
        response = api.post(
            "/api/v1/proveedores/",
            headers=tokens.admin_h,
            json={"nit": f"NIT-{uid()}", "razon_social": "Proveedor Auditado"},
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            evento = (
                db.query(Auditoria)
                .filter_by(modulo="proveedores", registro_id=str(response.json()["id_proveedor"]), accion="INSERT")
                .first()
            )
            assert evento is not None


class TestClientes:
    def test_listar_clientes(self, api, tokens):
        response = api.get("/api/v1/clientes/", headers=tokens.admin_h)
        assert response.status_code == 200
        assert len(response.json()) == 2

    def test_buscar_por_nombre_documento_email(self, api, tokens):
        for query in ("10000001", "cliente1@test.com"):
            response = api.get(f"/api/v1/clientes/?buscar={query}", headers=tokens.admin_h)
            assert response.status_code == 200
            assert len(response.json()) == 1
            assert response.json()[0]["id_cliente"] == 1
        # La búsqueda por nombre es parcial: "Activo" también coincide con "Inactivo".
        response = api.get("/api/v1/clientes/?buscar=Activo", headers=tokens.admin_h)
        assert response.status_code == 200
        assert {c["id_cliente"] for c in response.json()} == {1, 2}
        response = api.get("/api/v1/clientes/?buscar=Inactivo", headers=tokens.admin_h)
        assert [c["id_cliente"] for c in response.json()] == [2]

    def test_filtrar_estado(self, api, tokens):
        response = api.get("/api/v1/clientes/?estado=inactivo", headers=tokens.admin_h)
        assert response.status_code == 200
        assert all(c["estado"] == "inactivo" for c in response.json())

    def test_obtener_cliente(self, api, tokens):
        response = api.get("/api/v1/clientes/1", headers=tokens.vendedor_h)
        assert response.status_code == 200
        assert response.json()["numero_documento"] == "10000001"

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/clientes/99999", headers=tokens.admin_h).status_code == 404

    def test_crear_cliente(self, api, tokens):
        response = api.post(
            "/api/v1/clientes/",
            headers=tokens.admin_h,
            json={
                "tipo_documento": "CC",
                "numero_documento": f"DOC-{uid()}",
                "nombre": "  María  ",
                "apellido": "  Gómez  ",
                "email": "MARIA@TEST.COM",
                "telefono": " 3001112233 ",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["nombre"] == "María"
        assert body["apellido"] == "Gómez"
        assert body["email"] == "maria@test.com"
        assert body["telefono"] == "3001112233"

    def test_crear_documento_duplicado_409(self, api, tokens):
        response = api.post(
            "/api/v1/clientes/",
            headers=tokens.admin_h,
            json={
                "tipo_documento": "CC",
                "numero_documento": "10000001",
                "nombre": "Otro",
                "apellido": "Cliente",
            },
        )
        assert response.status_code == 409

    def test_crear_email_duplicado_409(self, api, tokens):
        response = api.post(
            "/api/v1/clientes/",
            headers=tokens.admin_h,
            json={
                "numero_documento": f"DOC-{uid()}",
                "nombre": "Otro",
                "apellido": "Cliente",
                "email": "CLIENTE1@TEST.COM",
            },
        )
        assert response.status_code == 409

    @pytest.mark.parametrize(
        "payload",
        [
            {"numero_documento": "123", "nombre": "Ana", "apellido": "Perez"},
            {"numero_documento": "1234", "nombre": "A", "apellido": "Perez"},
            {"numero_documento": "1234", "nombre": "Ana", "apellido": "P"},
            {"numero_documento": "1234", "nombre": "Ana", "apellido": "Perez", "tipo_documento": "RUT"},
            {"numero_documento": "1234", "nombre": "Ana", "apellido": "Perez", "email": "malo"},
        ],
    )
    def test_crear_invalido_422(self, api, tokens, payload):
        assert api.post("/api/v1/clientes/", headers=tokens.admin_h, json=payload).status_code == 422

    def test_actualizar_cliente(self, api, tokens):
        response = api.put(
            "/api/v1/clientes/1",
            headers=tokens.admin_h,
            json={"nombre": "Cliente Editado", "ciudad": "  Bogotá  "},
        )
        assert response.status_code == 200
        assert response.json()["nombre"] == "Cliente Editado"
        assert response.json()["ciudad"] == "Bogotá"

    def test_actualizar_documento_duplicado_409(self, api, tokens):
        response = api.put(
            "/api/v1/clientes/1",
            headers=tokens.admin_h,
            json={"tipo_documento": "NIT", "numero_documento": "900000004-4"},
        )
        assert response.status_code == 409

    def test_actualizar_email_duplicado_409(self, api, tokens):
        response = api.put(
            "/api/v1/clientes/1",
            headers=tokens.admin_h,
            json={"email": "CLIENTE2@TEST.COM"},
        )
        assert response.status_code == 409

    def test_desactivar_cliente(self, api, tokens):
        response = api.patch("/api/v1/clientes/1/desactivar", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["estado"] == "inactivo"

    def test_vendedor_lee_pero_no_crea(self, api, tokens):
        assert api.get("/api/v1/clientes/", headers=tokens.vendedor_h).status_code == 200
        assert api.post(
            "/api/v1/clientes/",
            headers=tokens.vendedor_h,
            json={"numero_documento": "12345", "nombre": "Nuevo", "apellido": "Cliente"},
        ).status_code == 403

    def test_bodeguero_no_lee_clientes(self, api, tokens):
        assert api.get("/api/v1/clientes/", headers=tokens.bodeguero_h).status_code == 403

    def test_auditoria_cliente(self, api, tokens, app_context):
        response = api.post(
            "/api/v1/clientes/",
            headers=tokens.admin_h,
            json={"numero_documento": f"DOC-{uid()}", "nombre": "Auditado", "apellido": "Cliente"},
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            assert db.query(Auditoria).filter_by(
                modulo="clientes", registro_id=str(response.json()["id_cliente"]), accion="INSERT"
            ).first() is not None


class TestUsuarios:
    def test_listar_usuarios_sin_password(self, api, tokens):
        response = api.get("/api/v1/usuarios/", headers=tokens.admin_h)
        assert response.status_code == 200
        assert len(response.json()) >= 3
        for user in response.json():
            assert "password_hash" not in user
            assert "password" not in user

    def test_filtrar_por_rol_y_estado(self, api, tokens):
        response = api.get("/api/v1/usuarios/?rol=vendedor&estado=activo", headers=tokens.admin_h)
        assert response.status_code == 200
        assert all(u["rol"] == "vendedor" and u["estado"] == "activo" for u in response.json())

    def test_obtener_usuario(self, api, tokens):
        response = api.get("/api/v1/usuarios/1", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["email"] == "admin@techstore.com"

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/usuarios/99999", headers=tokens.admin_h).status_code == 404

    def test_crear_usuario_y_login(self, api, tokens):
        email = f"nuevo-{uid().lower()}@test.com"
        response = api.post(
            "/api/v1/usuarios/",
            headers=tokens.admin_h,
            json={
                "nombre": "  Nuevo  ",
                "apellido": "  Usuario  ",
                "email": email.upper(),
                "password": "Clave123*",
                "rol": "vendedor",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["email"] == email
        assert body["nombre"] == "Nuevo"
        assert "password_hash" not in body
        login = api.post(
            "/api/v1/auth/login", json={"email": email, "password": "Clave123*"}
        )
        assert login.status_code == 200
        assert login.json()["usuario"]["id_usuario"] == body["id_usuario"]

    def test_crear_email_duplicado_409(self, api, tokens):
        response = api.post(
            "/api/v1/usuarios/",
            headers=tokens.admin_h,
            json={
                "nombre": "Otro",
                "apellido": "Admin",
                "email": "ADMIN@TECHSTORE.COM",
                "password": "123456",
            },
        )
        assert response.status_code == 409

    @pytest.mark.parametrize(
        "payload",
        [
            {"nombre": "A", "apellido": "Usuario", "email": "x@test.com", "password": "123456"},
            {"nombre": "Nuevo", "apellido": "U", "email": "x@test.com", "password": "123456"},
            {"nombre": "Nuevo", "apellido": "Usuario", "email": "malo", "password": "123456"},
            {"nombre": "Nuevo", "apellido": "Usuario", "email": "x@test.com", "password": "12345"},
            {"nombre": "Nuevo", "apellido": "Usuario", "email": "x@test.com", "password": "123456", "rol": "root"},
        ],
    )
    def test_crear_invalido_422(self, api, tokens, payload):
        assert api.post("/api/v1/usuarios/", headers=tokens.admin_h, json=payload).status_code == 422

    def test_actualizar_usuario(self, api, tokens):
        response = api.put(
            "/api/v1/usuarios/2",
            headers=tokens.admin_h,
            json={"nombre": "Laura", "rol": "bodeguero"},
        )
        assert response.status_code == 200
        assert response.json()["nombre"] == "Laura"
        assert response.json()["rol"] == "bodeguero"

    def test_actualizar_email_duplicado_409(self, api, tokens):
        response = api.put(
            "/api/v1/usuarios/2",
            headers=tokens.admin_h,
            json={"email": "ADMIN@TECHSTORE.COM"},
        )
        assert response.status_code == 409

    def test_cambiar_password_y_login(self, api, tokens):
        response = api.put(
            "/api/v1/usuarios/2",
            headers=tokens.admin_h,
            json={"password": "NuevaClave123*"},
        )
        assert response.status_code == 200
        assert api.post(
            "/api/v1/auth/login",
            json={"email": "vendedor@techstore.com", "password": "Vendedor123*"},
        ).status_code == 401
        assert api.post(
            "/api/v1/auth/login",
            json={"email": "vendedor@techstore.com", "password": "NuevaClave123*"},
        ).status_code == 200

    def test_no_puede_desactivarse_a_si_mismo(self, api, tokens):
        response = api.patch("/api/v1/usuarios/1/desactivar", headers=tokens.admin_h)
        assert response.status_code == 400
        assert "propia cuenta" in response.json()["detail"]

    def test_desactivar_otro_usuario(self, api, tokens):
        response = api.patch("/api/v1/usuarios/2/desactivar", headers=tokens.admin_h)
        assert response.status_code == 200
        assert response.json()["estado"] == "inactivo"
        assert api.post(
            "/api/v1/auth/login",
            json={"email": "vendedor@techstore.com", "password": "Vendedor123*"},
        ).status_code == 403

    def test_solo_admin_gestiona_usuarios(self, api, tokens):
        for token in (tokens.vendedor, tokens.bodeguero):
            headers = {"Authorization": f"Bearer {token}"}
            assert api.get("/api/v1/usuarios/", headers=headers).status_code == 403
            assert api.post(
                "/api/v1/usuarios/",
                headers=headers,
                json={
                    "nombre": "No",
                    "apellido": "Permitido",
                    "email": f"no-{uid()}@test.com",
                    "password": "123456",
                },
            ).status_code == 403

    def test_auditoria_usuario(self, api, tokens, app_context):
        email = f"audit-{uid().lower()}@test.com"
        response = api.post(
            "/api/v1/usuarios/",
            headers=tokens.admin_h,
            json={"nombre": "Auditado", "apellido": "Usuario", "email": email, "password": "123456"},
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            evento = db.query(Auditoria).filter_by(
                modulo="usuarios", registro_id=str(response.json()["id_usuario"]), accion="INSERT"
            ).first()
            assert evento is not None
            assert "password" not in (evento.datos_nuevos or "").lower()
            assert "hash" not in (evento.datos_nuevos or "").lower()


class TestProductos:
    def test_crear_producto_con_proveedor_y_categoria(self, api, tokens):
        producto = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 2,
                "sku": f"SKU-{uid()}",
                "nombre": "Producto completo",
                "marca": "Marca",
                "precio_compra": 1000,
                "precio_venta": 1500,
                "stock_minimo": 2,
            },
        )
        assert producto.status_code == 201
        assert producto.json()["stock_actual"] == 0
        body = producto.json()
        assert body["categoria_nombre"] == "Perifericos"
        assert body["proveedor_nombre"] == "Proveedor Dos"
        assert body["sku"] == body["sku"].upper()

    def test_crear_producto_categoria_inexistente_404(self, api, tokens):
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 99999,
                "id_proveedor": 1,
                "sku": f"SKU-{uid()}",
                "nombre": "Producto",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        )
        assert response.status_code == 404

    def test_crear_producto_proveedor_inexistente_404(self, api, tokens):
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 99999,
                "sku": f"SKU-{uid()}",
                "nombre": "Producto",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        )
        assert response.status_code == 404

    def test_crear_sku_duplicado_409(self, api, tokens, producto):
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": producto["sku"].lower(),
                "nombre": "Duplicado",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        )
        assert response.status_code == 409
        assert "SKU" in response.json()["detail"]

    def test_crear_precio_venta_menor_422(self, api, tokens):
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"SKU-{uid()}",
                "nombre": "Producto",
                "marca": "Marca",
                "precio_compra": 200,
                "precio_venta": 100,
            },
        )
        assert response.status_code == 422

    def test_listar_y_filtrar_productos(self, api, tokens, producto):
        assert api.get("/api/v1/productos/", headers=tokens.vendedor_h).status_code == 200
        by_category = api.get("/api/v1/productos/?id_categoria=1", headers=tokens.admin_h)
        assert by_category.status_code == 200
        assert all(p["id_categoria"] == 1 for p in by_category.json())
        by_state = api.get("/api/v1/productos/?estado=activo", headers=tokens.admin_h)
        assert all(p["estado"] == "activo" for p in by_state.json())

    def test_buscar_por_nombre_sku_marca(self, api, tokens, producto):
        for query in (producto["sku"], producto["nombre"].split()[0], producto["marca"]):
            response = api.get(f"/api/v1/productos/?buscar={query}", headers=tokens.admin_h)
            assert response.status_code == 200
            assert any(p["id_producto"] == producto["id_producto"] for p in response.json())

    def test_bajo_stock(self, api, tokens, producto):
        api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"stock_minimo": 10},
        )
        response = api.get("/api/v1/productos/?solo_bajo_stock=true", headers=tokens.admin_h)
        assert response.status_code == 200
        assert any(p["id_producto"] == producto["id_producto"] for p in response.json())
        bajo = api.get("/api/v1/productos/bajo-stock", headers=tokens.bodeguero_h)
        assert bajo.status_code == 200
        assert any(p["id_producto"] == producto["id_producto"] for p in bajo.json())

    def test_obtener_producto(self, api, tokens, producto):
        response = api.get(f"/api/v1/productos/{producto['id_producto']}", headers=tokens.bodeguero_h)
        assert response.status_code == 200
        assert response.json()["id_proveedor"] == 1

    def test_obtener_inexistente_404(self, api, tokens):
        assert api.get("/api/v1/productos/99999", headers=tokens.admin_h).status_code == 404

    def test_existencias(self, api, tokens, producto):
        response = api.get(
            f"/api/v1/productos/{producto['id_producto']}/existencias", headers=tokens.admin_h
        )
        assert response.status_code == 200
        body = response.json()
        assert body["stock_actual"] == 10
        assert body["bajo_stock"] is False
        assert body["proveedor_nombre"] == "Proveedor Uno"

    def test_actualizar_producto(self, api, tokens, producto):
        response = api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"nombre": "Producto editado", "precio_venta": 2000, "id_proveedor": 2},
        )
        assert response.status_code == 200
        assert response.json()["nombre"] == "Producto editado"
        assert response.json()["precio_venta"] == "2000.00"
        assert response.json()["id_proveedor"] == 2

    def test_actualizar_sku_duplicado_409(self, api, tokens, producto):
        otro = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"OTRO-{uid()}",
                "nombre": "Otro",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        ).json()
        response = api.put(
            f"/api/v1/productos/{otro['id_producto']}",
            headers=tokens.admin_h,
            json={"sku": producto["sku"]},
        )
        assert response.status_code == 409

    def test_actualizar_categoria_inexistente_404(self, api, tokens, producto):
        response = api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"id_categoria": 99999},
        )
        assert response.status_code == 404

    def test_actualizar_proveedor_inexistente_404(self, api, tokens, producto):
        response = api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"id_proveedor": 99999},
        )
        assert response.status_code == 404

    def test_bloquea_edicion_directa_stock(self, api, tokens, producto):
        """El catálogo no puede cambiar existencias: solo el módulo Inventario."""
        response = api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"stock_actual": 99},
        )
        assert response.status_code == 422
        assert any(
            error["loc"][-1] == "stock_actual" for error in response.json()["detail"]
        )
        assert api.get(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        ).json()["stock_actual"] == 10

    def test_actualizar_precio_venta_menor_422(self, api, tokens, producto):
        response = api.put(
            f"/api/v1/productos/{producto['id_producto']}",
            headers=tokens.admin_h,
            json={"precio_venta": 1},
        )
        assert response.status_code == 422

    def test_desactivar_producto(self, api, tokens, producto):
        response = api.patch(
            f"/api/v1/productos/{producto['id_producto']}/desactivar", headers=tokens.admin_h
        )
        assert response.status_code == 200
        assert response.json()["estado"] == "inactivo"

    def test_eliminar_producto_sin_historial_204(self, api, tokens):
        created = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"DEL-{uid()}",
                "nombre": "Eliminar",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        ).json()
        response = api.delete(
            f"/api/v1/productos/{created['id_producto']}", headers=tokens.admin_h
        )
        assert response.status_code == 204

    def test_eliminar_producto_con_historial_409(self, api, tokens, producto, compra):
        response = api.delete(
            f"/api/v1/productos/{producto['id_producto']}", headers=tokens.admin_h
        )
        assert response.status_code == 409
        assert "Desactívalo" in response.json()["detail"]

    def test_crear_no_acepta_stock_inicial_422(self, api, tokens):
        """Regla del instructor: el alta no define existencias."""
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"INI-{uid()}",
                "nombre": "Con stock inicial",
                "marca": "Marca",
                "precio_compra": 1000,
                "stock_actual": 7,
            },
        )
        assert response.status_code == 422
        assert any(
            error.get("loc", [None])[-1] == "stock_actual"
            for error in response.json()["detail"]
        )

    def test_producto_nuevo_nace_sin_existencias(self, api, tokens, app_context):
        """El inventario solo cambia con movimientos del módulo Inventario."""
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"NUEVO-{uid()}",
                "nombre": "Sin existencias iniciales",
                "marca": "Marca",
                "precio_compra": 1000,
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["stock_actual"] == 0
        with app_context["Session"]() as db:
            movimientos = (
                db.query(app_context["models"]["MovimientoInventario"])
                .filter_by(id_producto=body["id_producto"])
                .all()
            )
            assert movimientos == []

    def test_stock_cero_no_genera_kardex(self, api, tokens, app_context):
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"CERO-{uid()}",
                "nombre": "Sin stock",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        )
        assert response.status_code == 201
        assert response.json()["stock_actual"] == 0
        with app_context["Session"]() as db:
            assert db.query(app_context["models"]["MovimientoInventario"]).filter_by(
                id_producto=response.json()["id_producto"]
            ).count() == 0

    def test_auditoria_producto(self, api, tokens, app_context):
        response = api.post(
            "/api/v1/productos/",
            headers=tokens.admin_h,
            json={
                "id_categoria": 1,
                "id_proveedor": 1,
                "sku": f"AUD-{uid()}",
                "nombre": "Auditado",
                "marca": "Marca",
                "precio_compra": 1,
                "precio_venta": 2,
            },
        )
        assert response.status_code == 201
        with app_context["Session"]() as db:
            assert db.query(Auditoria).filter_by(
                modulo="productos", registro_id=str(response.json()["id_producto"]), accion="INSERT"
            ).first() is not None

    def test_solo_admin_escribe_productos(self, api, tokens, producto):
        for token in (tokens.vendedor, tokens.bodeguero):
            headers = {"Authorization": f"Bearer {token}"}
            assert api.post(
                "/api/v1/productos/",
                headers=headers,
                json={
                    "id_categoria": 1,
                    "id_proveedor": 1,
                    "sku": f"NO-{uid()}",
                    "nombre": "No permitido",
                    "marca": "Marca",
                    "precio_compra": 1,
                    "precio_venta": 2,
                },
            ).status_code == 403
            assert api.put(
                f"/api/v1/productos/{producto['id_producto']}",
                headers=headers,
                json={"nombre": "No permitido"},
            ).status_code == 403
