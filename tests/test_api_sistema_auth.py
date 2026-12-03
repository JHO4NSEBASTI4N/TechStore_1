"""Pruebas de endpoints de sistema, autenticación JWT y autorización."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import JWT_ALGORITHM, JWT_SECRET_KEY
from app.models.usuario import Usuario


class TestSistema:
    def test_raiz_expone_proyecto(self, api):
        response = api.get("/")
        assert response.status_code == 200
        body = response.json()
        assert body["proyecto"] == "TechStore API"
        assert body["version"] == "1.0.0"
        assert body["documentacion"] == "/docs"

    def test_health_responde_ok_y_base_temporal(self, api, test_database):
        response = api.get("/api/v1/health")
        assert response.status_code == 200
        body = response.json()
        assert body["estado"] == "ok"
        assert body["base_de_datos"] == test_database["name"]

    def test_openapi_contiene_endpoints_principales(self, api):
        response = api.get("/openapi.json")
        assert response.status_code == 200
        paths = response.json()["paths"]
        for path in (
            "/api/v1/auth/login",
            "/api/v1/usuarios/",
            "/api/v1/productos/",
            "/api/v1/compras/",
            "/api/v1/ventas/",
            "/api/v1/inventario/ajustes",
            "/api/v1/reportes/resumen-financiero",
            "/api/v1/reportes/exportar/excel",
            "/api/v1/auditoria/",
        ):
            assert path in paths

    def test_swagger_ui_disponible(self, api):
        assert api.get("/docs").status_code == 200

    def test_endpoint_inexistente_404(self, api):
        assert api.get("/api/v1/no-existe").status_code == 404

    def test_cors_origen_local_permitido(self, api):
        response = api.options(
            "/api/v1/productos/",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert response.status_code == 200
        assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


class TestLogin:
    def test_login_admin_ok(self, api):
        response = api.post(
            "/api/v1/auth/login",
            json={"email": "admin@techstore.com", "password": "Admin123*"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["access_token"]
        assert body["usuario"]["email"] == "admin@techstore.com"
        assert body["usuario"]["rol"] == "administrador"
        assert "password_hash" not in body["usuario"]
        assert "password" not in body["usuario"]

    @pytest.mark.parametrize(
        "email,password",
        [
            ("vendedor@techstore.com", "Vendedor123*"),
            ("bodega@techstore.com", "Bodega123*"),
        ],
    )
    def test_login_otros_roles(self, api, email, password):
        response = api.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 200
        assert response.json()["usuario"]["email"] == email

    def test_login_email_se_normaliza(self, api):
        response = api.post(
            "/api/v1/auth/login",
            json={"email": "  ADMIN@TECHSTORE.COM ", "password": "Admin123*"},
        )
        assert response.status_code == 200
        assert response.json()["usuario"]["email"] == "admin@techstore.com"

    @pytest.mark.parametrize(
        "email,password",
        [
            ("admin@techstore.com", "incorrecta"),
            ("nadie@techstore.com", "Admin123*"),
        ],
    )
    def test_login_credenciales_invalidas(self, api, email, password):
        response = api.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 401
        assert "detail" in response.json()

    def test_login_password_vacio_422(self, api):
        response = api.post(
            "/api/v1/auth/login",
            json={"email": "admin@techstore.com", "password": ""},
        )
        assert response.status_code == 422

    def test_login_payload_invalido_422(self, api):
        response = api.post(
            "/api/v1/auth/login", json={"email": "no-email", "password": "123"}
        )
        assert response.status_code == 422

    def test_login_usuario_inactivo(self, api, app_context):
        with app_context["Session"]() as db:
            user = db.query(Usuario).filter_by(email="vendedor@techstore.com").one()
            user.estado = "inactivo"
            db.commit()
        response = api.post(
            "/api/v1/auth/login",
            json={"email": "vendedor@techstore.com", "password": "Vendedor123*"},
        )
        assert response.status_code == 403
        assert "inactivo" in response.json()["detail"].lower()

    def test_login_registra_auditoria(self, api, app_context):
        response = api.post(
            "/api/v1/auth/login",
            json={"email": "admin@techstore.com", "password": "Admin123*"},
            headers={"X-Forwarded-For": "203.0.113.55"},
        )
        assert response.status_code == 200
        with app_context["Session"]() as db:
            evento = (
                db.query(app_context["models"]["Auditoria"])
                .filter_by(accion="LOGIN", modulo="autenticacion")
                .order_by(app_context["models"]["Auditoria"].id_auditoria.desc())
                .first()
            )
            assert evento is not None
            assert evento.id_usuario == 1
            assert evento.direccion_ip == "203.0.113.55"

    def test_login_fallido_no_revela_si_existe_usuario(self, api):
        no_existe = api.post(
            "/api/v1/auth/login",
            json={"email": "nadie@techstore.com", "password": "xxxx"},
        )
        mala_clave = api.post(
            "/api/v1/auth/login",
            json={"email": "admin@techstore.com", "password": "xxxx"},
        )
        assert no_existe.status_code == mala_clave.status_code == 401
        assert no_existe.json()["detail"] == mala_clave.json()["detail"]


class TestTokenOAuth2:
    def test_token_form_ok(self, api):
        response = api.post(
            "/api/v1/auth/token",
            data={"username": "vendedor@techstore.com", "password": "Vendedor123*"},
        )
        assert response.status_code == 200
        assert response.json()["usuario"]["rol"] == "vendedor"
        assert response.json()["access_token"]

    def test_token_form_mal_password(self, api):
        response = api.post(
            "/api/v1/auth/token",
            data={"username": "vendedor@techstore.com", "password": "mala"},
        )
        assert response.status_code == 401


class TestPerfilLogout:
    def test_me_admin(self, api, tokens):
        response = api.get("/api/v1/auth/me", headers=tokens.admin_h)
        assert response.status_code == 200
        body = response.json()
        assert body["id_usuario"] == 1
        assert body["rol"] == "administrador"
        assert "password_hash" not in body

    def test_me_requiere_token(self, api):
        response = api.get("/api/v1/auth/me")
        assert response.status_code == 401

    def test_me_token_malformado(self, api):
        response = api.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer no-es-jwt"}
        )
        assert response.status_code == 401

    def test_me_token_sin_sub(self, api):
        token = jwt.encode(
            {"email": "x@test.com", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
            JWT_SECRET_KEY,
            algorithm=JWT_ALGORITHM,
        )
        response = api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401

    def test_me_token_usuario_inexistente(self, api):
        token = jwt.encode(
            {"sub": "99999", "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
            JWT_SECRET_KEY,
            algorithm=JWT_ALGORITHM,
        )
        response = api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401

    def test_me_token_usuario_inactivo(self, api, app_context, tokens):
        with app_context["Session"]() as db:
            user = db.query(Usuario).filter_by(email="vendedor@techstore.com").one()
            user.estado = "inactivo"
            db.commit()
        response = api.get("/api/v1/auth/me", headers=tokens.vendedor_h)
        assert response.status_code == 401

    def test_logout_ok_y_audita(self, api, tokens, app_context):
        response = api.post("/api/v1/auth/logout", headers=tokens.admin_h)
        assert response.status_code == 200
        assert "mensaje" in response.json()
        with app_context["Session"]() as db:
            evento = (
                db.query(app_context["models"]["Auditoria"])
                .filter_by(accion="LOGOUT", id_usuario=1)
                .order_by(app_context["models"]["Auditoria"].id_auditoria.desc())
                .first()
            )
            assert evento is not None
            assert evento.modulo == "autenticacion"

    def test_logout_requiere_autenticacion(self, api):
        assert api.post("/api/v1/auth/logout").status_code == 401


class TestAutorizacionPorRol:
    @pytest.mark.parametrize(
        "method,path",
        [
            ("GET", "/api/v1/usuarios/"),
            ("POST", "/api/v1/usuarios/"),
            ("GET", "/api/v1/auditoria/"),
            ("GET", "/api/v1/reportes/resumen-financiero"),
            ("GET", "/api/v1/reportes/ventas"),
            ("GET", "/api/v1/reportes/productos-mas-vendidos"),
            ("POST", "/api/v1/productos/"),
            ("POST", "/api/v1/categorias/"),
            ("POST", "/api/v1/proveedores/"),
            ("GET", "/api/v1/clientes/"),
            ("POST", "/api/v1/ventas/"),
            ("GET", "/api/v1/ventas/"),
        ],
    )
    def test_bodeguero_no_puede_operaciones_ajenas(self, api, tokens, method, path):
        response = api.request(method, path, headers=tokens.bodeguero_h, json={})
        assert response.status_code == 403

    @pytest.mark.parametrize(
        "method,path",
        [
            ("GET", "/api/v1/usuarios/"),
            ("POST", "/api/v1/usuarios/"),
            ("GET", "/api/v1/auditoria/"),
            ("GET", "/api/v1/reportes/resumen-financiero"),
            ("GET", "/api/v1/reportes/compras"),
            ("POST", "/api/v1/productos/"),
            ("POST", "/api/v1/categorias/"),
            ("POST", "/api/v1/clientes/"),
            ("POST", "/api/v1/compras/"),
            ("GET", "/api/v1/compras/"),
            ("GET", "/api/v1/inventario/movimientos"),
            ("POST", "/api/v1/inventario/ajustes"),
            ("GET", "/api/v1/proveedores/"),
        ],
    )
    def test_vendedor_no_puede_operaciones_ajenas(self, api, tokens, method, path):
        response = api.request(method, path, headers=tokens.vendedor_h, json={})
        assert response.status_code == 403

    @pytest.mark.parametrize(
        "path",
        [
            "/api/v1/productos/",
            "/api/v1/categorias/",
            "/api/v1/inventario/alertas-stock",
            "/api/v1/reportes/dashboard",
        ],
    )
    def test_tres_roles_leen_recursos_comunes(self, api, tokens, path):
        for token in (tokens.admin, tokens.vendedor, tokens.bodeguero):
            response = api.get(path, headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 200, (path, response.text)

    def test_bodeguero_lee_compras_y_proveedores(self, api, tokens):
        assert api.get("/api/v1/compras/", headers=tokens.bodeguero_h).status_code == 200
        assert api.get("/api/v1/proveedores/", headers=tokens.bodeguero_h).status_code == 200
        assert api.get("/api/v1/inventario/movimientos", headers=tokens.bodeguero_h).status_code == 200

    def test_bodeguero_no_anula_compras(self, api, tokens):
        response = api.patch("/api/v1/compras/99999/anular", headers=tokens.bodeguero_h)
        assert response.status_code == 403

    def test_vendedor_lee_clientes_pero_no_crea(self, api, tokens):
        assert api.get("/api/v1/clientes/", headers=tokens.vendedor_h).status_code == 200
        response = api.post(
            "/api/v1/clientes/",
            headers=tokens.vendedor_h,
            json={
                "numero_documento": "12345",
                "nombre": "Nuevo",
                "apellido": "Cliente",
            },
        )
        assert response.status_code == 403

    def test_vendedor_lee_reportes_autorizados(self, api, tokens):
        assert api.get("/api/v1/reportes/ventas", headers=tokens.vendedor_h).status_code == 200
        assert api.get(
            "/api/v1/reportes/productos-mas-vendidos", headers=tokens.vendedor_h
        ).status_code == 200

    def test_bodeguero_lee_proveedores_pero_no_crea(self, api, tokens):
        assert api.get("/api/v1/proveedores/", headers=tokens.bodeguero_h).status_code == 200
        response = api.post(
            "/api/v1/proveedores/",
            headers=tokens.bodeguero_h,
            json={"nit": "12345", "razon_social": "Nuevo"},
        )
        assert response.status_code == 403

    def test_admin_ve_usuarios(self, api, tokens):
        response = api.get("/api/v1/usuarios/", headers=tokens.admin_h)
        assert response.status_code == 200
        emails = {u["email"] for u in response.json()}
        assert {"admin@techstore.com", "vendedor@techstore.com", "bodega@techstore.com"} <= emails


class TestPermisosReportes:
    def test_bodeguero_si_consulta_reporte_compras(self, api, tokens):
        response = api.get("/api/v1/reportes/compras", headers=tokens.bodeguero_h)
        assert response.status_code == 200
