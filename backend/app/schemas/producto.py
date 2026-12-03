"""Esquemas Pydantic para la entidad Producto.

Reglas de negocio de esta versión:

- El stock NO se define al crear el producto: el inventario lo controla
  únicamente el módulo de inventario (compras, ventas y ajustes).
- El precio de venta se calcula en el servidor a partir del precio de compra
  y un porcentaje de ganancia (markup sobre el costo). Si el cliente no envía
  precio_venta, se usa el porcentaje del .env (MARGEN_GANANCIA_DEFECTO).
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.config import MARGEN_GANANCIA_DEFECTO
from app.core.precios import calcular_precio_venta


class ProductoBase(BaseModel):
    id_categoria: int = Field(..., gt=0)
    id_proveedor: int = Field(..., gt=0)
    sku: str = Field(..., min_length=2, max_length=50)
    nombre: str = Field(..., min_length=2, max_length=150)
    marca: str = Field(..., min_length=1, max_length=80)
    descripcion: str | None = None
    precio_compra: Decimal = Field(..., ge=0)
    precio_venta: Decimal | None = Field(default=None, ge=0)
    stock_minimo: int = Field(default=5, ge=0)
    estado: Literal["activo", "inactivo"] = "activo"

    @field_validator("precio_venta", mode="before")
    @classmethod
    def calcular_si_falta(cls, valor: Any, info: Any) -> Any:
        """Si no llega precio_venta, se calcula con el porcentaje por defecto."""
        if valor is not None and valor != "":
            return valor
        datos = info.data or {}
        costo = datos.get("precio_compra")
        porcentaje = datos.get("porcentaje_ganancia", MARGEN_GANANCIA_DEFECTO)
        if costo is None:
            return valor
        return calcular_precio_venta(costo, porcentaje)

    @model_validator(mode="after")
    def validar_precios(self) -> "ProductoBase":
        if self.precio_venta is None:
            self.precio_venta = calcular_precio_venta(
                self.precio_compra, MARGEN_GANANCIA_DEFECTO
            )
        if self.precio_venta < self.precio_compra:
            raise ValueError(
                "El precio_venta debe ser mayor o igual al precio_compra."
            )
        return self


class ProductoCreate(BaseModel):
    """Datos para registrar un producto.

    No acepta stock_actual: el inventario nace en cero y solo cambia con
    movimientos del módulo Inventario. Enviarlo produce un error 422.
    """

    id_categoria: int = Field(..., gt=0)
    id_proveedor: int = Field(..., gt=0)
    sku: str = Field(..., min_length=2, max_length=50)
    nombre: str = Field(..., min_length=2, max_length=150)
    marca: str = Field(..., min_length=1, max_length=80)
    descripcion: str | None = None
    precio_compra: Decimal = Field(..., ge=0)
    precio_venta: Decimal | None = Field(default=None, ge=0)
    porcentaje_ganancia: Decimal | None = Field(default=None, ge=0, le=500)
    stock_minimo: int = Field(default=5, ge=0)
    estado: Literal["activo", "inactivo"] = "activo"

    # El stock no se define en el alta: si llega stock_actual se rechaza con 422
    # en lugar de ignorarlo en silencio.
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validar_y_calcular(self) -> "ProductoCreate":
        porcentaje = (
            self.porcentaje_ganancia
            if self.porcentaje_ganancia is not None
            else Decimal(str(MARGEN_GANANCIA_DEFECTO))
        )
        if self.precio_venta is None:
            self.precio_venta = calcular_precio_venta(self.precio_compra, porcentaje)
        if self.precio_venta < self.precio_compra:
            raise ValueError(
                "El precio de venta no puede ser menor que el precio de compra."
            )
        self.porcentaje_ganancia = porcentaje
        return self


class ProductoUpdate(BaseModel):
    """Datos editables del producto. stock_actual no es editable."""

    # Cualquier campo fuera de esta lista (por ejemplo stock_actual) se rechaza.
    model_config = ConfigDict(extra="forbid")

    id_categoria: int | None = Field(default=None, gt=0)
    id_proveedor: int | None = Field(default=None, gt=0)
    sku: str | None = Field(default=None, min_length=2, max_length=50)
    nombre: str | None = Field(default=None, min_length=2, max_length=150)
    marca: str | None = Field(default=None, min_length=1, max_length=80)
    descripcion: str | None = None
    precio_compra: Decimal | None = Field(default=None, ge=0)
    precio_venta: Decimal | None = Field(default=None, ge=0)
    porcentaje_ganancia: Decimal | None = Field(default=None, ge=0, le=500)
    stock_minimo: int | None = Field(default=None, ge=0)
    estado: Literal["activo", "inactivo"] | None = None
    # porcentaje_ganancia: recibe el % elegido y el servicio recalcula el precio.
    # (el campo ya está declarado arriba; se mantiene para claridad)


class ProductoOut(BaseModel):
    id_producto: int
    id_categoria: int
    id_proveedor: int
    sku: str
    nombre: str
    marca: str
    descripcion: str | None = None
    precio_compra: Decimal
    precio_venta: Decimal
    porcentaje_ganancia: Decimal | None = None
    stock_actual: int
    stock_minimo: int
    estado: str
    categoria_nombre: str | None = None
    proveedor_nombre: str | None = None
    creado_en: datetime
    actualizado_en: datetime

    model_config = ConfigDict(from_attributes=True)


class VerificacionSkuOut(BaseModel):
    """Respuesta de la validación en tiempo real del código SKU."""

    sku: str
    disponible: bool
    mensaje: str
    producto_existente: dict | None = None


class VerificacionNombreOut(BaseModel):
    """Respuesta de la validación en tiempo real de nombre + marca + categoría."""

    nombre: str
    marca: str
    id_categoria: int | None = None
    disponible: bool
    mensaje: str
    producto_existente: dict | None = None
