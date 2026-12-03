"""Pruebas unitarias de seguridad JWT y validaciones Pydantic.

No requieren conexión a la base de datos. Ejecutables con:
    TECHSTORE_TEST_SKIP_DB=1 pytest tests/test_unit_seguridad_esquemas.py
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import JWT_ALGORITHM, JWT_SECRET_KEY
from app.core.security import (
    create_access_token,
    hash_password,
    obtener_ip_cliente,
    verify_password,
)
from app.schemas.auth import LoginRequest
from app.schemas.categoria import CategoriaCreate
from app.schemas.cliente import ClienteCreate
from app.schemas.compra import CompraCreate
from app.schemas.inventario import AjusteInventarioCreate
from app.schemas.producto import ProductoCreate, ProductoUpdate
from app.schemas.proveedor import ProveedorCreate
from app.schemas.usuario import UsuarioCreate
from app.schemas.venta import DetalleVentaCreate, VentaCreate


class TestPasswords:
    def test_hash_no_guarda_texto_plano(self):
        hashed = hash_password("ClaveSegura123*")
        assert hashed != "ClaveSegura123*"
        assert hashed.startswith("$2")
        assert len(hashed) == 60

    def test_hash_distinto_para_misma_clave(self):
        assert hash_password("ClaveSegura123*") != hash_password("ClaveSegura123*")

    def test_verifica_clave_correcta(self):
        assert verify_password("ClaveSegura123*", hash_password("ClaveSegura123*"))

    def test_rechaza_clave_incorrecta(self):
        assert not verify_password("otra", hash_password("ClaveSegura123*"))

    @pytest.mark.parametrize("malo", ["", "hash-invalido", "$2b$12$incompleto"])
    def test_verify_password_nunca_lanza_con_hash_invalido(self, malo):
        assert verify_password("cualquiera", malo) is False


class TestJWT:
    def _user(self, **overrides):
        data = {"id_usuario": 42, "email": "test@techstore.com", "rol": "vendedor"}
        data.update(overrides)
        return SimpleNamespace(**data)

    def test_token_contiene_claims(self):
        token = create_access_token(self._user())
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        assert payload["sub"] == "42"
        assert payload["email"] == "test@techstore.com"
        assert payload["rol"] == "vendedor"
        assert "iat" in payload and "exp" in payload

    def test_token_expira_en_el_futuro(self):
        token = create_access_token(self._user())
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        assert payload["exp"] > datetime.now(timezone.utc).timestamp()

    def test_token_firmado_con_otra_clave_es_invalido(self):
        payload = {
            "sub": "1",
            "email": "x@test.com",
            "rol": "administrador",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        }
        token = jwt.encode(payload, "clave-incorrecta", algorithm=JWT_ALGORITHM)
        with pytest.raises(jwt.InvalidSignatureError):
            jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])

    def test_token_expirado_es_invalido(self):
        payload = {
            "sub": "1",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        }
        token = jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
        with pytest.raises(jwt.ExpiredSignatureError):
            jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])

    def test_algoritmo_none_no_es_aceptado(self):
        token = jwt.encode({"sub": "1"}, key="", algorithm="none")
        with pytest.raises(jwt.PyJWTError):
            jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])


class TestIP:
    def test_prioriza_x_forwarded_for(self):
        request = SimpleNamespace(
            headers={"x-forwarded-for": "203.0.113.10, 10.0.0.1"},
            client=SimpleNamespace(host="127.0.0.1"),
        )
        assert obtener_ip_cliente(request) == "203.0.113.10"

    def test_limita_longitud_ip(self):
        request = SimpleNamespace(
            headers={"x-forwarded-for": "1" * 100}, client=None
        )
        assert len(obtener_ip_cliente(request)) == 45

    def test_sin_cliente_ni_header(self):
        request = SimpleNamespace(headers={}, client=None)
        assert obtener_ip_cliente(request) is None


class TestEsquemasAuthUsuario:
    def test_login_valido(self):
        datos = LoginRequest(email="admin@techstore.com", password="Admin123*")
        assert str(datos.email) == "admin@techstore.com"

    def test_login_email_invalido(self):
        with pytest.raises(ValidationError):
            LoginRequest(email="no-es-email", password="Admin123*")

    @pytest.mark.parametrize("password", ["", "123", "x" * 129])
    def test_login_password_fuera_de_rango(self, password):
        with pytest.raises(ValidationError):
            LoginRequest(email="admin@techstore.com", password=password)

    def test_usuario_create_valido(self):
        user = UsuarioCreate(
            nombre="Ana", apellido="Perez", email="ANA@TEST.COM", password="123456"
        )
        assert user.rol == "vendedor"
        assert user.estado == "activo"

    @pytest.mark.parametrize(
        "campo,valor",
        [
            ("nombre", "A"),
            ("apellido", "B"),
            ("email", "correo-malo"),
            ("password", "12345"),
            ("rol", "superadmin"),
            ("estado", "bloqueado"),
        ],
    )
    def test_usuario_create_invalido(self, campo, valor):
        data = {
            "nombre": "Ana",
            "apellido": "Perez",
            "email": "ana@test.com",
            "password": "123456",
        }
        data[campo] = valor
        with pytest.raises(ValidationError):
            UsuarioCreate(**data)


class TestEsquemasProducto:
    def _data(self, **overrides):
        data = {
            "id_categoria": 1,
            "id_proveedor": 1,
            "sku": "SKU-001",
            "nombre": "Producto",
            "marca": "Marca",
            "precio_compra": 100,
            "precio_venta": 150,
        }
        data.update(overrides)
        return data

    def test_producto_valido_defaults(self):
        p = ProductoCreate(**self._data())
        assert not hasattr(p, "stock_actual")
        assert p.stock_minimo == 5
        assert p.estado == "activo"

    @pytest.mark.parametrize(
        "campo,valor",
        [
            ("id_categoria", 0),
            ("id_proveedor", -1),
            ("sku", "A"),
            ("nombre", "X"),
            ("marca", ""),
            ("precio_compra", -0.01),
            ("precio_venta", -1),
            
            ("stock_minimo", -1),
            ("estado", "agotado"),
        ],
    )
    def test_producto_campos_invalidos(self, campo, valor):
        with pytest.raises(ValidationError):
            ProductoCreate(**self._data(**{campo: valor}))

    def test_precio_venta_menor_que_compra(self):
        with pytest.raises(ValidationError, match="precio_venta"):
            ProductoCreate(**self._data(precio_compra=200, precio_venta=199.99))

    def test_precio_venta_igual_compra_es_valido(self):
        p = ProductoCreate(**self._data(precio_compra=200, precio_venta=200))
        assert p.precio_venta == p.precio_compra

    def test_update_parcial_no_exige_todos_los_campos(self):
        update = ProductoUpdate(precio_venta=999)
        assert update.model_dump(exclude_unset=True) == {"precio_venta": 999}


class TestEsquemasMaestros:
    @pytest.mark.parametrize(
        "modelo,data",
        [
            (CategoriaCreate, {"nombre": "A"}),
            (CategoriaCreate, {"nombre": "Categoría", "estado": "borrada"}),
            (ProveedorCreate, {"nit": "123", "razon_social": "Proveedor"}),
            (ProveedorCreate, {"nit": "1234", "razon_social": "X"}),
            (ProveedorCreate, {"nit": "1234", "razon_social": "Proveedor", "email": "malo"}),
            (ClienteCreate, {"numero_documento": "123", "nombre": "Ana", "apellido": "Perez"}),
            (ClienteCreate, {"numero_documento": "1234", "nombre": "A", "apellido": "Perez"}),
            (ClienteCreate, {"numero_documento": "1234", "nombre": "Ana", "apellido": "Perez", "tipo_documento": "RUT"}),
        ],
    )
    def test_validaciones_maestros(self, modelo, data):
        with pytest.raises(ValidationError):
            modelo(**data)

    def test_cliente_valido(self):
        c = ClienteCreate(
            numero_documento="12345678",
            nombre="Ana",
            apellido="Perez",
            email="ana@test.com",
        )
        assert c.tipo_documento == "CC"
        assert c.estado == "activo"


class TestEsquemasComprasVentas:
    def test_compra_requiere_al_menos_un_detalle(self):
        with pytest.raises(ValidationError):
            CompraCreate(id_proveedor=1, numero_factura="FC-1", detalles=[])

    @pytest.mark.parametrize(
        "detalle",
        [
            {"id_producto": 0, "cantidad": 1, "precio_unitario": 100},
            {"id_producto": 1, "cantidad": 0, "precio_unitario": 100},
            {"id_producto": 1, "cantidad": 1, "precio_unitario": -1},
        ],
    )
    def test_detalle_compra_invalido(self, detalle):
        with pytest.raises(ValidationError):
            CompraCreate(id_proveedor=1, numero_factura="FC-1", detalles=[detalle])

    @pytest.mark.parametrize("impuesto", [-1, 100.01])
    def test_compra_impuesto_fuera_de_rango(self, impuesto):
        with pytest.raises(ValidationError):
            CompraCreate(
                id_proveedor=1,
                numero_factura="FC-1",
                impuesto_porcentaje=impuesto,
                detalles=[{"id_producto": 1, "cantidad": 1, "precio_unitario": 100}],
            )

    def test_compra_estado_invalido(self):
        with pytest.raises(ValidationError):
            CompraCreate(
                id_proveedor=1,
                numero_factura="FC-1",
                estado="anulada",
                detalles=[{"id_producto": 1, "cantidad": 1, "precio_unitario": 100}],
            )

    def test_venta_requiere_detalle(self):
        with pytest.raises(ValidationError):
            VentaCreate(id_cliente=1, detalles=[])

    def test_venta_metodo_pago_invalido(self):
        with pytest.raises(ValidationError):
            VentaCreate(
                id_cliente=1,
                metodo_pago="bitcoin",
                detalles=[{"id_producto": 1, "cantidad": 1}],
            )

    def test_venta_precio_unitario_opcional(self):
        venta = VentaCreate(id_cliente=1, detalles=[{"id_producto": 1, "cantidad": 2}])
        assert venta.detalles[0].precio_unitario is None
        assert venta.numero_factura is None

    def test_descuento_no_puede_superar_bruto_si_hay_precio(self):
        with pytest.raises(ValidationError, match="descuento"):
            DetalleVentaCreate(
                id_producto=1, cantidad=2, precio_unitario=100, descuento=201
            )

    def test_descuento_sin_precio_unitario_lo_valida_el_servicio(self):
        detalle = DetalleVentaCreate(
            id_producto=1, cantidad=2, descuento=999
        )
        assert detalle.descuento == 999

    def test_ajuste_tipo_invalido(self):
        with pytest.raises(ValidationError):
            AjusteInventarioCreate(
                id_producto=1, tipo_movimiento="entrada", cantidad=1, motivo="Prueba"
            )

    @pytest.mark.parametrize("motivo", ["", "ab"])
    def test_ajuste_motivo_corto(self, motivo):
        with pytest.raises(ValidationError):
            AjusteInventarioCreate(
                id_producto=1,
                tipo_movimiento="devolucion",
                cantidad=1,
                motivo=motivo,
            )
